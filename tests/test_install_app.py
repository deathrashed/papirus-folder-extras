import configparser
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class InstallAppTest(unittest.TestCase):
    def test_installs_a_desktop_launcher_and_matching_icon(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="papirus launcher ") as scratch:
            data = Path(scratch) / "XDG data"
            result = subprocess.run(
                [sys.executable, "-B", str(project / "install_app.py")],
                check=False, cwd=scratch, env={**os.environ, "XDG_DATA_HOME": str(data)},
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            launcher = data / "applications" / "net.local.papirus-folder-extras.desktop"
            desktop = configparser.ConfigParser(interpolation=None)
            desktop.read(launcher, encoding="utf-8")
            app = desktop["Desktop Entry"]
            self.assertEqual(app["Name"], "Papirus Folder Extras")
            self.assertEqual(app["Type"], "Application")
            self.assertFalse(app.getboolean("Terminal"))
            self.assertIn(f'"{project / "gui.py"}"', app["Exec"])
            self.assertEqual(app["StartupWMClass"], launcher.stem)
            icon = data / "icons" / "hicolor" / "scalable" / "apps" / (app["Icon"] + ".svg")
            self.assertEqual(icon.read_bytes(), (project / "papirus_folder_extras" / "assets" / "icon.svg").read_bytes())

    def test_package_launcher_works_after_leaving_checkout(self):
        import shlex

        with tempfile.TemporaryDirectory() as scratch:
            env = {**os.environ, "XDG_DATA_HOME": scratch}
            subprocess.run([sys.executable, "-B", "-m", "papirus_folder_extras", "--install-desktop"],
                           env=env, check=True, capture_output=True)
            desktop, = (Path(scratch) / "applications").glob("*.desktop")
            config = configparser.ConfigParser(interpolation=None)
            config.read(desktop)
            command = shlex.split(config["Desktop Entry"]["Exec"])
            result = subprocess.run([*command, "--version"], check=False, cwd=scratch, env=env,
                                    text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Papirus Folder Extras", result.stdout)

    def test_appimage_launcher_survives_unmount(self):
        from unittest.mock import patch

        from papirus_folder_extras import install_app

        with tempfile.TemporaryDirectory() as scratch:
            appimage = Path(scratch) / "Papirus Extras.AppImage"
            appimage.touch()
            mount = Path(scratch) / ".mount"
            with patch.dict(os.environ, XDG_DATA_HOME=scratch, APPIMAGE=str(appimage), APPDIR=str(mount)), \
                    patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", str(mount / "AppRun")):
                install_app.main()
            desktop, = (Path(scratch) / "applications").glob("*.desktop")
            self.assertIn(f'Exec="{appimage}"', desktop.read_text().splitlines())
