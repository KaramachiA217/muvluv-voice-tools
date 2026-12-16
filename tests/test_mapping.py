from pathlib import Path
import os
import sqlite3
import sys
import tempfile
import types
import unittest


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

AGE_REVERSE = ROOT / "tools" / "AgeReVerse_rUGP"
if str(AGE_REVERSE) not in sys.path:
    sys.path.insert(0, str(AGE_REVERSE))
_pkg = types.ModuleType("rUGP")
_pkg.__path__ = [str(AGE_REVERSE)]
sys.modules.setdefault("rUGP", _pkg)

from rUGP.formats.rio.crsa import read_crsa_record
from rUGP.formats.rio.crsa_vm_stream import parse_crsa_vm_stream
from muv_voice import core


class MappingStructureTests(unittest.TestCase):
    def test_no_text_voice_gets_source_note_without_inventing_dialogue(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT 1 AS clip_id, 'voice' AS category,
                   '' AS text_ja, '' AS text_en, '' AS text_zh,
                   'TM-pack @ 0x29eb834f · 命令 2 · 片段 1/1' AS context_label,
                   '[]' AS canonical_speakers_json,
                   1 AS safe_single, 1 AS exists_flag
            UNION ALL
            SELECT 2, 'voice', 'text', '', '',
                   'TM-pack @ 0x1 · 命令 3 · 片段 1/1',
                   '[]', 1, 1
            """
        ).fetchall()
        empty, normal = [core._row_to_item(row) for row in rows]
        self.assertEqual(empty["source_note"], core.VOICE_NO_TEXT_NOTE)
        self.assertTrue(empty["context_label"].endswith(core.VOICE_NO_TEXT_NOTE))
        self.assertEqual(empty["text_ja"], "")
        self.assertEqual(normal["source_note"], "")
        self.assertNotIn(core.VOICE_NO_TEXT_NOTE, normal["context_label"])
        conn.close()

    def test_overlay_scripts_cover_all_base_scan_locations(self):
        expected = {"ml": 253, "mla": 255}
        for game_id, expected_count in expected.items():
            with self.subTest(game_id=game_id):
                profile = core.PROFILES[game_id]
                if not (
                    profile.overlay_file is not None
                    and profile.overlay_file.is_file()
                    and all(path.is_file() for path in profile.volumes)
                    and (ROOT / profile.scan_json).is_file()
                ):
                    self.skipTest("local game archives are required for overlay validation")
                sizes = [path.stat().st_size for path in profile.volumes]
                overlay = core._scan_overlay_scripts(profile, sizes)
                self.assertEqual(len(overlay), expected_count)
                locations = {(row["volume"], row["rel_offset"]) for row in overlay}
                self.assertEqual(len(locations), expected_count)
                scan_locations = {
                    (int(row["vol"].rsplit("vol", 1)[-1]), int(row["off"]))
                    for row in core._load_json(ROOT / profile.scan_json)
                    if str(row.get("vol", "")).startswith(profile.scan_prefix)
                }
                self.assertEqual(locations, scan_locations)

    def test_photonflowers_overlay_uses_allocation_unit_four(self):
        profile = core.PROFILES["pf"]
        if not (
            profile.overlay_file is not None
            and profile.overlay_file.is_file()
            and all(path.is_file() for path in profile.volumes)
            and (ROOT / profile.scan_json).is_file()
        ):
            self.skipTest("local photonflowers archives are required for overlay validation")
        sizes = [path.stat().st_size for path in profile.volumes]
        overlay = core._scan_overlay_scripts(profile, sizes)
        self.assertEqual(len(overlay), 11)
        base_locations = {
            (int(row["vol"].rsplit("vol", 1)[-1]), int(row["off"]))
            for row in core._load_json(ROOT / profile.scan_json)
            if str(row.get("vol", "")).startswith(profile.scan_prefix)
        }
        self.assertEqual(len(base_locations), 201)
        overlay_locations = {
            (row["volume"], row["rel_offset"]) for row in overlay
        }
        self.assertTrue(overlay_locations.issubset(base_locations))

    def test_multi_clip_dialogues_preserve_every_counter_occurrence(self):
        cases = (
            ("local/games/muvluv-alternative/alternative16.rio", 0x43D36138, 376, 377),
            ("local/games/muvluv-alternative/alternative16.rio", 0x4450E7F6, 119, 120),
            ("local/games/muvluv-alternative/alternative16.rio", 0x448BB35C, 160, 161),
        )
        if not all((ROOT / relative_path).is_file() for relative_path, *_rest in cases):
            self.skipTest("local game archives are required for multi-clip validation")
        for relative_path, offset, expected_distinct, expected_clips in cases:
            with self.subTest(offset=hex(offset)):
                record = read_crsa_record(ROOT / relative_path, offset)
                parsed = parse_crsa_vm_stream(record.plaintext, "mla")
                messages = [
                    command
                    for command in parsed["commands"]
                    if command.get("name") == "CVmMsg3"
                    and command.get("fields", {}).get("second_records")
                ]
                occurrences = [
                    record_[0]
                    for command in messages
                    for record_ in command["fields"]["second_records"]
                    if record_ and record_[0]
                ]
                suffix = [
                    item
                    for item in parsed["suffix_references"]
                    if isinstance(item, dict)
                    and item.get("name") == "COptimizedObs"
                    and isinstance(item.get("key"), int)
                ]
                self.assertEqual(len(set(occurrences)), expected_distinct)
                self.assertEqual(len(suffix), expected_distinct)
                self.assertEqual(len(occurrences), expected_clips)

    def test_flat_reference_hints_identify_second_volume(self):
        sizes = (1000, 500)
        rel_offset = 124
        global_offset = sizes[0] + rel_offset
        key = (((global_offset >> 1) + core.KEY_BASE_A) & core.U32_MASK)
        scripts = [
            {
                "parsed": {
                    "commands": [],
                    "suffix_references": [
                        {"kind": "object", "name": "COptimizedObs", "key": key}
                    ],
                }
            }
        ]
        hints = core._flat_reference_hints(scripts, sizes, {rel_offset})
        self.assertEqual(hints[rel_offset], {2})

    def test_resolve_asset_handles_ml_second_volume_and_mla_third_key_base(self):
        ml_profile = core.PROFILES["ml"]
        ml_sizes = (1000, 500, 300)
        ml_rel = 78
        ml_global = ml_sizes[0] + ml_rel
        ml_key = (((ml_global >> 1) + core.KEY_BASE_A) & core.U32_MASK)
        ml_info = {
            "sizes": ml_sizes,
            "loc_to_asset": {(2, ml_rel): 42},
        }
        self.assertEqual(core._resolve_asset(ml_profile, ml_key, ml_info), 42)

        mla_profile = core.PROFILES["mla"]
        mla_sizes = (1000, 500, 300)
        mla_rel = 78
        mla_key = (((mla_rel >> 1) + core.KEY_BASE_B) & core.U32_MASK)
        mla_info = {
            "sizes": mla_sizes,
            "loc_to_asset": {(3, mla_rel): 84},
        }
        self.assertEqual(core._resolve_asset(mla_profile, mla_key, mla_info), 84)

        pm_profile = core.PROFILES["pm"]
        pm_sizes = (
            1_913_545_000,
            1_903_007_556,
            2_121_421_700,
            1_848_048_356,
        )
        pm_rel = 12_344
        pm_global = pm_sizes[0] + pm_sizes[1] + pm_sizes[2] + pm_rel
        self.assertGreater(pm_global, 2**32)
        pm_key = (((pm_global >> 2) + core.KEY_BASE_A) & core.U32_MASK)
        pm_info = {
            "sizes": pm_sizes,
            "loc_to_asset": {(4, pm_rel): 126},
        }
        self.assertEqual(core._resolve_asset(pm_profile, pm_key, pm_info), 126)

    def test_unknown_dot_separated_group_label_is_not_safe_single(self):
        profile = core.PROFILES["pf"]
        aliases, canonical_set = core._character_config(profile)
        result = core._attribute_clips(
            {"ja": "【助手Ａ・Ｂ・Ｃ】「テスト」"},
            1,
            aliases,
            canonical_set,
        )
        attribution = result[3][0]
        self.assertEqual(attribution["category"], "voice_group")
        self.assertEqual(attribution["safe_single"], 0)


@unittest.skipUnless(
    core.DEFAULT_DB.is_file(),
    "run python -m muv_voice.core or build_database() before integration tests",
)
class MappingDatabaseTests(unittest.TestCase):
    def test_audit_and_expected_clip_counts(self):
        audit = core.audit_database()
        self.assertTrue(audit["ok"], audit)
        self.assertEqual(audit["total_invariant_failures"], 0)
        self.assertEqual(audit["total_unresolved_command_assets"], 0)
        self.assertEqual(audit["total_missing_voice_assets"], 0)
        self.assertEqual(audit["total_catalog_uncovered_assets"], 0)
        expected_clips = {
            "ml": 26937,
            "mla": 25161,
            "pf": 7707,
            "pm": 20940,
            "te": 18127,
            "tm": 3838,
            "tda00": 2502,
            "tda01": 5930,
            "tda02": 5056,
            "tda03": 5451,
        }
        self.assertTrue(set(expected_clips) <= set(audit["games"]))
        with core.connect() as conn:
            for game_id, expected in expected_clips.items():
                actual = conn.execute(
                    "SELECT COUNT(*) FROM voice_clips WHERE game_id=?",
                    (game_id,),
                ).fetchone()[0]
                self.assertEqual(actual, expected, game_id)
            self.assertEqual(audit["total_voice_placeholders"], 352)
            placeholders = conn.execute(
                """
                SELECT canonical_speaker, COUNT(*) AS count
                FROM voice_placeholders WHERE game_id='pm'
                GROUP BY canonical_speaker
                """
            ).fetchall()
            self.assertEqual(
                [(row["canonical_speaker"], row["count"]) for row in placeholders],
                [("清十郎", 352)],
            )
            for offset, expected_clips, expected_placeholders in (
                (0x485D9060, 286, 251),
                (0x61D6569C, 160, 101),
            ):
                row = conn.execute(
                    """
                    SELECT voice_clip_count, voice_placeholder_count, voice_invariant
                    FROM scripts WHERE game_id='pm' AND block_offset=?
                    """,
                    (offset,),
                ).fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row["voice_clip_count"], expected_clips)
                self.assertEqual(
                    row["voice_placeholder_count"], expected_placeholders
                )
                self.assertEqual(row["voice_invariant"], 1)
            pf_languages = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN text_en <> '' AND text_zh = '' THEN 1 ELSE 0 END) AS en,
                    SUM(CASE WHEN text_zh <> '' AND text_en = '' THEN 1 ELSE 0 END) AS zh,
                    SUM(CASE WHEN text_en <> '' AND text_zh <> '' THEN 1 ELSE 0 END) AS both_langs
                FROM dialogues WHERE game_id='pf'
                """
            ).fetchone()
            self.assertGreater(pf_languages["en"], 0)
            self.assertGreater(pf_languages["zh"], 0)
            self.assertEqual(pf_languages["both_langs"], 0)
            row = conn.execute(
                """
                SELECT voice_clip_count, voice_invariant
                FROM scripts WHERE game_id='mla' AND block_offset=?
                """,
                (0x43D36138,),
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["voice_clip_count"], 377)
            self.assertEqual(row["voice_invariant"], 1)

    def test_query_and_export_preserve_index_and_audio(self):
        result = core.query_catalog(
            filters={
                "games": ["mla"],
                "speakers": ["御剣冥夜"],
                "categories": ["voice"],
                "safe_only": True,
            },
            limit=1,
        )
        self.assertGreater(result["total"], 0)
        item = result["items"][0]
        detail = core.get_item_detail(item_id=item["item_id"])
        self.assertIsNotNone(detail)
        self.assertEqual(detail["canonical_speaker"], "御剣冥夜")
        with tempfile.TemporaryDirectory(prefix="_voice_export_test_", dir=ROOT) as tmp:
            export_root = Path(tmp) / "exports"
            manifest = core.export_items(
                filters={"games": ["mla"], "asset_id": item["asset_id"]},
                options={
                    "organize_by_character": True,
                    "link_mode": "hardlink",
                    "label": "test",
                },
                export_root=export_root,
            )
            self.assertEqual(manifest["exported_items"], 1)
            self.assertEqual(manifest["unique_wav_files"], 1)
            out_dir = export_root / Path(manifest["directory"]).name
            if not out_dir.exists():
                out_dir = Path(manifest["directory"])
            self.assertTrue((out_dir / "index.tsv").is_file())
            self.assertTrue((out_dir / "manifest.json").is_file())
            exported_wav = next(out_dir.rglob("*.wav"))
            self.assertTrue(os.path.samefile(ROOT / item["wav_path"], exported_wav))
            copied_manifest = core.export_items(
                filters={"games": ["mla"], "asset_id": item["asset_id"]},
                options={
                    "organize_by_character": True,
                    "link_mode": "copy",
                    "label": "copy",
                },
                export_root=export_root,
            )
            copied_dir = Path(copied_manifest["directory"])
            if not copied_dir.exists():
                copied_dir = Path(tmp) / "exports" / Path(copied_manifest["directory"]).name
            copied_wav = next(copied_dir.rglob("*.wav"))
            self.assertFalse(os.path.samefile(ROOT / item["wav_path"], copied_wav))

    def test_missing_filter_finds_unavailable_audio_references(self):
        result = core.query_catalog(
            filters={"categories": ["missing"]},
            limit=20,
        )
        self.assertFalse(any(item["exists"] for item in result["items"]))
        filters = core.get_filters()
        category_counts = {
            item["category"]: item["count"] for item in filters["categories"]
        }
        self.assertEqual(category_counts["missing"], result["total"])

    def test_schema_metadata_and_placeholder_speaker_filter(self):
        meta = core.get_meta()
        self.assertEqual(meta["schema_version"], str(core.DB_SCHEMA_VERSION))
        self.assertEqual(meta["builder_version"], core.BUILDER_VERSION)
        result = core.query_catalog(
            filters={
                "games": ["pm"],
                "speakers": ["清十郎"],
                "categories": ["voice_placeholder"],
            },
            limit=250,
        )
        self.assertEqual(result["total"], 352)
        self.assertTrue(result["items"])
        self.assertTrue(
            all(item["category"] == "voice_placeholder" for item in result["items"])
        )
        second_page = core.query_catalog(
            filters={
                "games": ["pm"],
                "speakers": ["清十郎"],
                "categories": ["voice_placeholder"],
            },
            limit=250,
            offset=250,
        )
        self.assertEqual(second_page["total"], 352)
        self.assertEqual(len(second_page["items"]), 102)


if __name__ == "__main__":
    unittest.main()
