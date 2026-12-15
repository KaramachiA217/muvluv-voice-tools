from pathlib import Path
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import types
import unittest
import uuid
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from muv_voice import core, fpd


def _wav_bytes() -> bytes:
    data = b"\x00\x00\x00\x00"
    fmt = struct.pack("<HHIIHH", 1, 1, 8000, 16000, 2, 16)
    return (
        b"RIFF"
        + struct.pack("<I", 36 + len(data))
        + b"WAVEfmt "
        + struct.pack("<I", len(fmt))
        + fmt
        + b"data"
        + struct.pack("<I", len(data))
        + data
    )


def _acl_has_inherited_entries(path: Path) -> bool:
    result = subprocess.run(
        ["icacls", str(path)],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr or result.stdout)
    return "(I)" in result.stdout


def _build_pe_with_key_table(key: bytes) -> bytes:
    header = bytearray(0x200)
    header[:2] = b"MZ"
    struct.pack_into("<I", header, 0x3C, 0x80)
    header[0x80:0x84] = b"PE\0\0"
    coff = 0x84
    struct.pack_into("<H", header, coff, 0x8664)
    struct.pack_into("<H", header, coff + 2, 1)
    struct.pack_into("<H", header, coff + 16, 0xF0)
    optional = coff + 20
    struct.pack_into("<H", header, optional, 0x20B)
    struct.pack_into("<I", header, optional + 60, len(header))

    section = bytearray(0x10400)
    section[: len(fpd.KEY_SIGNATURE)] = fpd.KEY_SIGNATURE
    reference_offset = 0x40
    section[reference_offset : reference_offset + 3] = b"\x30\x84\x3b"
    struct.pack_into("<I", section, reference_offset + 3, 0x1000 + 0x100)
    static_table = bytes(a ^ b for a, b in zip(key, fpd.MD5_STREAM))
    section[0x100 : 0x100 + len(static_table)] = static_table

    section_header = optional + 0xF0
    struct.pack_into("<I", header, section_header + 8, len(section))
    struct.pack_into("<I", header, section_header + 12, 0x1000)
    struct.pack_into("<I", header, section_header + 16, len(section))
    struct.pack_into("<I", header, section_header + 20, len(header))
    struct.pack_into("<I", header, section_header + 36, 0x40000040)
    return bytes(header) + bytes(section)


def _write_synthetic_pack(
    root: Path,
    key: bytes,
    files: list[tuple[str, bytes]],
) -> Path:
    offsets: list[int] = []
    running = 0
    for _name, data in files:
        offsets.append(running)
        running += len(data)
    name_blob = bytearray()
    table = bytearray()
    for index, ((name, data), offset) in enumerate(zip(files, offsets)):
        name_rel = len(name_blob)
        name_blob += name.encode("utf-8") + b"\0"
        name_offset = 0x38 + len(files) * 32 + name_rel
        table += struct.pack(">QQQQ", name_offset, offset, len(data), 0)
    index_plain = bytes(table + name_blob)
    data_start = 0x38 + len(index_plain)
    header = bytearray(0x38)
    header[:4] = b"FPD\0"
    struct.pack_into(">IQQ", header, 4, 1, len(files), data_start)
    xor = fpd.PeriodicXor(key)
    payload = b"".join(xor.apply(data) for _name, data in files)
    pack_path = root / "pack.bin"
    pack_path.write_bytes(
        bytes(header) + xor.apply(index_plain) + payload
    )
    return pack_path


class FpdFormatTests(unittest.TestCase):
    def test_voice_identity_and_text_normalization(self):
        self.assertEqual(fpd.voice_character_key("127_ナレーター_00_N0001"), "ナレーター")
        self.assertEqual(fpd.voice_character_key("010_WF4女_00_B0001"), "WF4女")
        self.assertEqual(fpd.voice_character_key("悠陽_DA_P0001"), "悠陽")
        self.assertEqual(fpd.clean_text("一つ\\w二つ\\n三つ\\p"), "一つ二つ 三つ")
        self.assertEqual(fpd.normalize_speaker_label("ＮＯＲＡＤ職員"), "NORAD職員")
        self.assertEqual(fpd.normalize_speaker_label("――"), "")
        self.assertEqual(
            fpd.split_speaker_labels("柚香・エレン・雫"),
            ["柚香", "エレン", "雫"],
        )
        self.assertTrue(
            fpd.is_group_speaker(
                "デモ隊メンバー",
                ["デモ隊メンバー"],
                lambda label: label.endswith("たち"),
            )
        )
        self.assertEqual(fpd.classify_audio("root/voice/a.fcd"), "voice")
        self.assertEqual(fpd.classify_audio("root/bgm/b.fcd"), "bgm")
        self.assertEqual(fpd.classify_audio("root/se/c.fcd"), "se")
        entries = [
            fpd.FpdEntry(0, "root/voice/a.xml", 0, 1, 0),
            fpd.FpdEntry(1, "root/voice/a.fcd", 1, 1, 0),
        ]
        self.assertEqual([entry.name for entry in fpd.audio_entries(entries)], ["root/voice/a.fcd"])

    def test_normalize_ogg_accepts_whitespace_tail_only(self):
        page = b"OggS" + bytes(22) + b"\x00"
        self.assertEqual(fpd.normalize_ogg(page + b"\x0a"), page)
        with self.assertRaises(ValueError):
            fpd.normalize_ogg(page + b"junk")

    @unittest.skipUnless(
        os.name == "nt" and shutil.which("icacls"),
        "Windows ACL inheritance is required",
    )
    def test_decoded_wav_inherits_destination_permissions(self):
        ogg = b"OggS" + bytes(22) + b"\x00"
        fcd = b"FCD\0" + struct.pack(">HHI", 1, 0, 12) + ogg
        root = ROOT / f"_fpd_acl_test_{os.getpid()}_{uuid.uuid4().hex}"
        root.mkdir()
        try:
            target_dir = root / "wav"
            target_dir.mkdir()
            control = target_dir / "control.bin"
            control.write_bytes(b"control")
            self.assertTrue(_acl_has_inherited_entries(control))

            pack_path = root / "pack.bin"
            pack_path.write_bytes(fcd)
            cache_dir = root / "cache"
            cache_dir.mkdir()
            scratch_dir = Path(tempfile.mkdtemp(prefix="scratch_", dir=cache_dir))
            state = fpd._WorkerState(
                pack=pack_path.open("rb"),
                key=bytes(fpd.KEY_LENGTH),
                data_start=0,
                vgmstream="fake-vgmstream",
                scratch_dir=scratch_dir,
                te_cipher=None,
            )
            target = target_dir / "decoded.wav"

            def fake_run(command, **_kwargs):
                Path(command[2]).write_bytes(_wav_bytes())
                return types.SimpleNamespace(returncode=0, stderr=b"")

            try:
                with mock.patch.object(fpd, "_WORKER_STATE", state), mock.patch.object(
                    fpd.subprocess, "run", side_effect=fake_run
                ):
                    results = fpd._decode_fpd_batch(
                        [(1, 0, len(fcd), str(target))]
                    )
            finally:
                state.pack.close()

            self.assertEqual(results, [(1, None)])
            self.assertTrue(_acl_has_inherited_entries(target))
        finally:
            if root.parent == ROOT:
                shutil.rmtree(root, ignore_errors=True)

    def test_synthetic_pack_populates_catalog_without_game_data(self):
        key = bytes(range(256)) * 256
        xml = (
            b'<scene label="Test Scene">'
            b'<message speaker="Hero" voice="100_Hero_T0001" '
            b'text="Hello\\w world!" __line__="10"/>'
            b'<message text="Unvoiced line" __line__="20"/>'
            b'<bgm_play id="100_BGM" __line__="30"/>'
            b'<se_play id="100_SE" __line__="40"/>'
            b'<bgm_stop id="missing-stop" __line__="50"/>'
            b"</scene>"
        )
        files = [
            ("root/assets/data_spec/adv/game/voice/100_Hero_T0001.fcd", b"voice"),
            ("root/assets/data_spec/adv/game/bgm/100_BGM.fcd", b"bgm"),
            ("root/assets/data_spec/adv/game/se/100_SE.fcd", b"se"),
            ("root/assets/data_spec/adv/game/scr/001.xml", xml),
        ]
        with tempfile.TemporaryDirectory(prefix="_fpd_test_", dir=ROOT) as tmp:
            root = Path(tmp)
            exe = root / "game.exe"
            exe.write_bytes(_build_pe_with_key_table(key))
            pack_path = _write_synthetic_pack(root, key, files)
            wav_root = root / "wav"
            wav_root.mkdir()
            pack = fpd.parse_fpd_pack(pack_path, key)
            for entry in fpd.audio_entries(pack.entries):
                (wav_root / fpd.wav_name(types.SimpleNamespace(wav_prefix="t_"), entry)).write_bytes(
                    _wav_bytes()
                )
            profile = types.SimpleNamespace(
                game_id="t",
                title="Test FPD",
                short_title="T",
                schema_name="fpd",
                languages=("ja",),
                volume_paths=("pack.bin",),
                volume_labels=("T-pack",),
                volumes=(pack_path,),
                wav_dir="wav",
                wav_prefix="t_",
                wav_root=wav_root,
                executable_file=exe,
                codec_dll_file=None,
            )
            conn = sqlite3.connect(":memory:")
            conn.row_factory = sqlite3.Row
            core._create_schema(conn)
            conn.execute(
                "INSERT INTO games VALUES (?,?,?,?,?,?)",
                ("t", "Test FPD", "T", "fpd", '["ja"]', 1),
            )
            result = fpd.populate_database(
                conn,
                profile,
                read_wav_info=core._read_wav_info,
                is_group_label=core._is_group_label,
            )
            core._finalize_assets_and_counts(conn)
            core._populate_catalog(conn)
            stats = result["stats"]
            self.assertEqual(stats["scripts_ok"], 1)
            self.assertEqual(stats["dialogues"], 2)
            self.assertEqual(stats["voice_clips"], 1)
            self.assertEqual(stats["assets_total"], 3)
            self.assertEqual(stats["wav_present"], 3)
            self.assertEqual(stats["invariant_failures"], 0)
            self.assertEqual(stats["unresolved_voice_assets"], 0)
            self.assertEqual(stats["unresolved_command_assets"], 0)
            clip = conn.execute("SELECT * FROM voice_clips").fetchone()
            self.assertEqual(clip["safe_single"], 1)
            self.assertEqual(clip["canonical_speaker"], "Hero")
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM catalog_items WHERE category='voice'"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM catalog_items WHERE category='bgm'"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM catalog_items WHERE category='sfx'"
                ).fetchone()[0],
                1,
            )
            conn.close()


@unittest.skipUnless(
    core.DEFAULT_DB.is_file(),
    "run python -m muv_voice.prepare or core.build_database() before FPD integration tests",
)
class FpdDatabaseTests(unittest.TestCase):
    EXPECTED = {
        "te": {"scripts": 159, "clips": 18127, "assets": 19032},
        "tda00": {"scripts": 13, "clips": 2502, "assets": 2732},
        "tda01": {"scripts": 17, "clips": 5930, "assets": 6271},
        "tda02": {"scripts": 122, "clips": 5056, "assets": 5509},
        "tda03": {"scripts": 106, "clips": 5451, "assets": 5918},
    }

    def test_real_fpd_database_counts_and_audit(self):
        audit = core.audit_database()
        self.assertTrue(audit["ok"], audit)
        self.assertTrue(set(self.EXPECTED) <= set(audit["games"]))
        with core.connect() as conn:
            for game_id, expected in self.EXPECTED.items():
                with self.subTest(game_id=game_id):
                    scripts = conn.execute(
                        """
                        SELECT COUNT(*) FROM scripts
                        WHERE game_id=? AND status='ok' AND source_kind='fpd'
                        """,
                        (game_id,),
                    ).fetchone()[0]
                    clips = conn.execute(
                        "SELECT COUNT(*) FROM voice_clips WHERE game_id=?",
                        (game_id,),
                    ).fetchone()[0]
                    assets = conn.execute(
                        """
                        SELECT COUNT(*), COALESCE(SUM(exists_flag), 0)
                        FROM audio_assets WHERE game_id=?
                        """,
                        (game_id,),
                    ).fetchone()
                    game_audit = audit["games"][game_id]
                    self.assertEqual(scripts, expected["scripts"])
                    self.assertEqual(clips, expected["clips"])
                    self.assertEqual(assets[0], expected["assets"])
                    self.assertEqual(assets[1], expected["assets"])
                    self.assertEqual(game_audit["invariant_failures"], 0)
                    self.assertEqual(game_audit["unresolved_command_assets"], 0)
                    self.assertEqual(game_audit["missing_voice_assets"], 0)
                    self.assertEqual(game_audit["catalog_uncovered_assets"], 0)
            explicit = conn.execute(
                """
                SELECT canonical_speaker FROM voice_clips
                WHERE game_id='tda00'
                  AND track_ids_json LIKE '%"100_当直司令_A_Z0001"%'
                LIMIT 1
                """
            ).fetchone()
            self.assertEqual(explicit["canonical_speaker"], "テイラー大将")
            reused = {
                row["speaker_label"]: (row["canonical_speaker"], row["category"])
                for row in conn.execute(
                    """
                    SELECT speaker_label, canonical_speaker, category
                    FROM voice_clips
                    WHERE game_id='te'
                      AND track_ids_json LIKE '%"01_1巻範囲_01_02"%'
                    """
                )
            }
            self.assertEqual(reused["ステラ"], ("ステラ", "voice"))
            self.assertEqual(reused["一同"], ("一同", "voice_group"))
            placeholder = conn.execute(
                """
                SELECT canonical_speaker, category FROM voice_clips
                WHERE game_id='tda03'
                  AND track_ids_json LIKE '%"401_NORAD職員_TDA03A_N0001戦"%'
                LIMIT 1
                """
            ).fetchone()
            self.assertEqual(placeholder["canonical_speaker"], "NORAD職員")
            self.assertEqual(placeholder["category"], "voice")
            multi = conn.execute(
                """
                SELECT vc.clip_id, vc.canonical_speaker, vc.category
                FROM voice_clips vc
                WHERE vc.game_id='tda01'
                  AND vc.speaker_label='柚香・エレン・雫'
                LIMIT 1
                """
            ).fetchone()
            self.assertEqual(multi["canonical_speaker"], "柚香 / エレン / 雫")
            self.assertEqual(multi["category"], "voice_group")
            members = conn.execute(
                """
                SELECT canonical_speaker FROM clip_characters
                WHERE clip_id=? ORDER BY canonical_speaker
                """,
                (multi["clip_id"],),
            ).fetchall()
            self.assertEqual(
                {row["canonical_speaker"] for row in members},
                {"エレン", "雫", "柚香"},
            )

    def test_real_fpd_catalog_query_and_export(self):
        filters = {
            "games": ["te"],
            "categories": ["voice"],
            "safe_only": True,
        }
        result = core.query_catalog(filters=filters, limit=1)
        self.assertGreater(result["total"], 0)
        item = result["items"][0]
        self.assertEqual(item["game_id"], "te")
        self.assertTrue(item["exists"])
        detail = core.get_item_detail(item_id=item["item_id"])
        self.assertIsNotNone(detail)
        self.assertEqual(detail["game_id"], "te")
        with tempfile.TemporaryDirectory(prefix="_fpd_export_test_", dir=ROOT) as tmp:
            export_filters = {
                **filters,
                "asset_id": item["asset_id"],
            }
            manifest = core.export_items(
                filters=export_filters,
                options={
                    "organize_by_character": True,
                    "link_mode": "hardlink",
                    "label": "fpd-test",
                },
                export_root=Path(tmp) / "exports",
            )
            self.assertGreaterEqual(manifest["exported_items"], 1)
            self.assertEqual(manifest["unique_wav_files"], 1)
            out_dir = Path(manifest["directory"])
            if not out_dir.exists():
                out_dir = Path(tmp) / "exports" / out_dir.name
            self.assertTrue((out_dir / "index.tsv").is_file())
            self.assertTrue((out_dir / "manifest.json").is_file())
            exported_wav = next(out_dir.rglob("*.wav"))
            self.assertTrue(os.path.samefile(ROOT / item["wav_path"], exported_wav))


if __name__ == "__main__":
    unittest.main()
