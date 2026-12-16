import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_generate import ICON, make_theme


class EntrypointTest(unittest.TestCase):
    def test_package_reports_version_without_starting_qt(self):
        result = subprocess.run([sys.executable, "-m", "papirus_folder_extras", "--version"],
                                check=False, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"^Papirus Folder Extras \d+\.\d+\.\d+")

    def test_no_source_never_exports_sample_artwork(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            make_theme(root / "base")
            result = subprocess.run(
                [sys.executable, "-m", "papirus_folder_extras", "--generate", "--base-theme",
                 str(root / "base"), "--output", str(root / "out")],
                check=False, capture_output=True, text=True, timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--custom-icons", result.stderr)
            self.assertFalse((root / "out").exists())

    def test_checkout_launcher_can_generate_outside_checkout(self):
        launcher = Path(__file__).resolve().parents[1] / "gui.py"
        with tempfile.TemporaryDirectory() as scratch:
            make_theme(Path(scratch) / "base")
            (Path(scratch) / "sample.svg").write_text(ICON)
            result = subprocess.run(
                [sys.executable, "-B", str(launcher), "--generate", "--base-theme", "base",
                 "--output", "out", "--custom-icons", ".", "--select", "sample", "--design", "alternative"],
                check=False, cwd=scratch, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["names"], ["folder-extra-custom-sample"])
            self.assertTrue((Path(scratch) / "out/48x48/places/folder-extra-custom-sample.svg").is_file())
