import contextlib
import io
from pathlib import Path
import sys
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

from muv_voice import core, prepare


class PrepareHelperTests(unittest.TestCase):
    @staticmethod
    def _oor_prefix() -> bytes:
        writer = prepare._BitWriter()
        writer.write(2, 0)
        writer.write(4, 2)
        writer.write(2, 0)
        writer.write(2, 0)
        writer.write(3, 1)
        writer.write(2, 2)
        writer.write(4, 8)
        writer.write(4, 11)
        writer.write(1, 1)
        writer.align()
        writer.write(2, 0)
        writer.write(4, 0)
        writer.write(4, 1)
        writer.write(1, 0)
        writer.write(8, 2)
        writer.write(2, 0)
        writer.write(1, 1)
        writer.write(1, 0)
        writer.align()
        writer.write(8, 0x42)
        return writer.to_bytes()

    def test_parse_oor_output_tracks_volume_boundaries(self):
        output = "\n".join(
            [
                "processing: volume-one.rio",
                ".oor 00000 found at offset 0x001000 (size 0x0020) **skipped",
                ".oor 00001 found at offset 0x003000 (size 0x0040) **skipped",
                "processing: volume-one.rio.002",
                ".oor 00002 found at offset 0x000100 (size 0x0080) **skipped",
                "done: 3 files",
            ]
        )
        manifest = prepare.parse_oor_output(output, [0x10000, 0x10000])
        self.assertEqual(
            manifest,
            {
                "0": {"vol": 0, "off": 0x1000, "size": 0x20},
                "1": {"vol": 0, "off": 0x3000, "size": 0x40},
                "2": {"vol": 1, "off": 0x100, "size": 0x80},
            },
        )

    def test_parse_oor_output_rejects_out_of_range_stream(self):
        output = "\n".join(
            [
                "processing: volume-one.rio",
                ".oor 00000 found at offset 0x00fff0 (size 0x0020) **skipped",
                "done: 1 files",
            ]
        )
        with self.assertRaises(prepare.PrepareError):
            prepare.parse_oor_output(output, [0x10000])

    def test_build_offset_map_handles_flat_and_per_volume_profiles(self):
        manifest = {
            "0": {"vol": 0, "off": 100, "size": 20},
            "1": {"vol": 1, "off": 200, "size": 30},
        }
        flat = prepare.build_offset_map(core.PROFILES["ml"], manifest)
        self.assertEqual(flat, {"100": 0, "200": 1})
        per_volume = prepare.build_offset_map(core.PROFILES["pf"], manifest)
        self.assertEqual(
            per_volume,
            {"0": {"100": 0}, "1": {"200": 1}},
        )

    def test_build_flat_offset_map_rejects_duplicate_relative_offsets(self):
        manifest = {
            "0": {"vol": 0, "off": 100, "size": 20},
            "1": {"vol": 1, "off": 100, "size": 30},
        }
        with self.assertRaises(prepare.PrepareError):
            prepare.build_offset_map(core.PROFILES["ml"], manifest)

    def test_normalize_manifest_supports_legacy_file_paths(self):
        manifest = prepare._normalize_manifest(
            core.PROFILES["mla"],
            {
                "0": {
                    "off": 100,
                    "size": 20,
                    "file": "muvluv alternative/alternative16.rio",
                },
                "1": {
                    "off": 200,
                    "size": 30,
                    "file": "muvluv alternative/alternative16.rio.003",
                },
            },
        )
        self.assertEqual(manifest["0"], {"vol": 0, "off": 100, "size": 20})
        self.assertEqual(manifest["1"], {"vol": 2, "off": 200, "size": 30})

    def test_repack_oor_splits_oversized_pages_and_preserves_packets(self):
        prefix = self._oor_prefix()
        original_page = prepare._encode_oor_audio_page(0, [1] * 160) + b"\x01" * 160
        final_page = prepare._encode_oor_audio_page(1, [1]) + b"\x01"
        original = prefix + original_page + final_page
        adapted = prepare.repack_oor_for_vgmstream(original)
        self.assertIsNotNone(adapted)
        reader = prepare._BitReader(adapted, len(prefix) * 8)
        pages = []
        while reader.pos // 8 < len(adapted):
            _version, flags, _extra = prepare._read_oor_page_header(reader)
            sizes = prepare._read_oor_size_header(reader)
            pages.append((flags, sizes))
            reader.pos += sum(sizes) * 8
            if flags & 1:
                break
        self.assertEqual([len(sizes) for _flags, sizes in pages], [128, 32, 1])
        self.assertEqual(sum(sum(sizes) for _flags, sizes in pages), 161)
        self.assertTrue(pages[-1][0] & 1)

    def test_repack_oor_pads_short_final_page(self):
        prefix = self._oor_prefix()
        original = prefix + prepare._encode_oor_audio_page(1, [1]) + b"\x01"
        adapted = prepare.repack_oor_for_vgmstream(original)
        self.assertIsNotNone(adapted)
        self.assertEqual(adapted[: len(prefix)], prefix)
        self.assertEqual(adapted[-1], 0)
        self.assertEqual(len(adapted) - len(prefix), 512)

    def test_main_reports_unknown_profile_cleanly(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            exit_code = prepare.main(["--games", "unknown"])
        self.assertEqual(exit_code, 1)
        self.assertIn(
            "prepare failed: Unknown game profiles: unknown",
            stderr.getvalue(),
        )


if __name__ == "__main__":
    unittest.main()
