"""Exercise the standalone application in an empty user profile."""
import json
import os
import subprocess
import sys
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

from PyInstaller.archive.readers import CArchiveReader

binary = Path(sys.argv[1]).resolve(strict=True)
archive = CArchiveReader(str(binary))
tray = "papirus_folder_extras/assets/tray/"
assert zlib.decompress(archive.extract(tray + "libpfetray.so.z")).startswith(b"\x7fELF")
assert archive.extract(tray + "main.qml")
assert archive.extract(tray + "metadata.json")
with TemporaryDirectory(prefix="papirus test ") as scratch:
    home = Path(scratch)
    env = dict(os.environ, HOME=scratch, XDG_DATA_HOME=scratch, XDG_CONFIG_HOME=scratch,
               XDG_CACHE_HOME=scratch, QT_QPA_PLATFORM="offscreen", PYTHONPATH="")

    def run(*args):
        return subprocess.check_output([binary, *args], cwd=home, env=env, text=True, timeout=30)

    print(run("--version").strip())
    run("--install-desktop")
    desktop, = (home / "applications").glob("*.desktop")
    assert f'Exec="{binary}"' in desktop.read_text().splitlines()
    assert (home / "icons/hicolor/scalable/apps" / (desktop.stem + ".svg")).is_file()
    places = home / "base/48x48/places"
    places.mkdir(parents=True)
    assets = Path(__file__).resolve().parents[1] / "papirus_folder_extras/assets"
    (places / "folder.svg").write_bytes((assets / "default.svg").read_bytes())
    (home / "example.svg").write_bytes((assets / "icon.svg").read_bytes())
    result = json.loads(run("--generate", "--custom-icons", ".", "--base-theme", "base", "--output", "out",
                            "--fixed", "--design", "alternative"))
    assert result["names"] == ["folder-extra-custom-example"]
    assert (home / "out/48x48/places/folder-extra-custom-example.svg").is_file()
    small = home / "out/16x16/places/folder-extra-custom-example.svg"
    assert "ColorScheme-Text" in small.read_text()

    app = subprocess.Popen([binary], cwd=home, env=env)
    try:
        app.wait(timeout=6)
        raise RuntimeError(f"GUI exited during startup with status {app.returncode}")
    except subprocess.TimeoutExpired:
        app.terminate()
        app.wait(timeout=10)
