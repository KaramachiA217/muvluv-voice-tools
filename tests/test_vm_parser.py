from pathlib import Path
import sys
import types
import unittest


ROOT = Path(__file__).resolve().parents[1]
AGE_REVERSE = ROOT / "tools" / "AgeReVerse_rUGP"
if str(AGE_REVERSE) not in sys.path:
    sys.path.insert(0, str(AGE_REVERSE))

# The bundled copy normally lives behind a tools/rUGP link. Make the package
# importable here without relying on link recreation on Windows.
_pkg = types.ModuleType("rUGP")
_pkg.__path__ = [str(AGE_REVERSE)]
sys.modules.setdefault("rUGP", _pkg)

from rUGP.formats.rio.crsa import read_crsa_record
from rUGP.formats.rio.crsa_vm_stream import parse_crsa_vm_stream


CASES = (
    ("ml", "local/games/muvluv/muvluv16.rio", 0x7B8477FE),
    ("mla", "local/games/muvluv-alternative/alternative16.rio", 0x43E354FC),
    ("mla", "local/games/muvluv-alternative/alternative16.rio", 0x44970084),
    ("mla", "local/games/muvluv-alternative/alternative16.rio.002", 0x12B39DF6),
)


class VmParserTests(unittest.TestCase):
    @unittest.skipUnless(
        all((ROOT / relative_path).is_file() for _schema, relative_path, _offset in CASES),
        "local game archive is required for the VM parser integration test",
    )
    def test_previously_unhandled_objects_parse_whole_script(self):
        for schema, relative_path, offset in CASES:
            with self.subTest(schema=schema, offset=hex(offset)):
                record = read_crsa_record(ROOT / relative_path, offset)
                result = parse_crsa_vm_stream(record.plaintext, schema)
                self.assertGreater(result["command_count"], 0)
                self.assertTrue(
                    any(command["name"] == "CVmMsg3" for command in result["commands"])
                )


if __name__ == "__main__":
    unittest.main()
