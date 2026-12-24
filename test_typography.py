import unittest
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).parent / "src"))
from typography import configure_serif


class Typography(unittest.TestCase):
    def test_match_and_override(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for weight in ("Regular", "Bold"):
                (root / f"SourceHanSerifCN-{weight}.otf").touch()
            env = {}
            configure_serif(env, [root])
            self.assertEqual(env["HJFY_CJK_ITALIC"], env["HJFY_CJK_SERIF_BOLD"])
            medium = root / "SourceHanSerifCN-Medium.otf"
            medium.touch()
            env = {}
            configure_serif(env, [root])
            self.assertEqual(env["HJFY_CJK_ITALIC"], str(medium))
            env = {"HJFY_CJK_ITALIC": "override.ttf"}
            configure_serif(env, [root])
            self.assertEqual(env["HJFY_CJK_ITALIC"], "override.ttf")

    def test_external_family_or_no_fonts(self):
        with TemporaryDirectory() as folder:
            env = {}
            configure_serif(env, [Path(folder)])
            self.assertEqual(env, {})
            env = {"HJFY_CJK_SERIF": "other.ttf"}
            (Path(folder) / "SourceHanSerifCN-Medium.otf").touch()
            configure_serif(env, [Path(folder)])
            self.assertEqual(env, {"HJFY_CJK_SERIF": "other.ttf"})
