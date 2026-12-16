from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from muv_voice import gui


class GuiI18nTests(unittest.TestCase):
    def tearDown(self):
        gui.set_language("zh")

    def test_language_normalization_and_english_ui_text(self):
        self.assertEqual(gui.normalize_language("en-US"), "en")
        self.assertEqual(gui.normalize_language("zh_CN"), "zh")
        with self.assertRaises(ValueError):
            gui.normalize_language("fr")

        gui.set_language("en")
        self.assertEqual(gui.current_language(), "en")
        self.assertEqual(gui.tr("作品"), "Titles")
        self.assertEqual(gui.tr("Muv-Luv 语音地图"), "Muv-Luv Voice Atlas")
        self.assertEqual(
            gui.trf("共 {total:,} 条", total=121649),
            "121,649 items",
        )
        context = gui._display_context_label(
            "TM-pack @ 0x29eb834f · 命令 2 · 片段 1/1 · 脚本未提供独立台词"
        )
        self.assertIn("command 2", context)
        self.assertIn("clip 1/1", context)
        self.assertIn("No independent script dialogue", context)

        gui.set_language("zh")
        self.assertEqual(gui.tr("作品"), "作品")


if __name__ == "__main__":
    unittest.main()
