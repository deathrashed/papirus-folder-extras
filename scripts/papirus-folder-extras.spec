import sys
import zlib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

data = collect_data_files("papirus_folder_extras", includes=[
    "assets/*.svg", "assets/*.qss", "assets/tray/*.qml", "assets/tray/*.json",
])
sys.path.insert(0, str(Path(SPECPATH).parent))
from papirus_folder_extras.plasma import PLUGIN, build_plugin

# Keep Plasma's native plugin out of PyInstaller's bundled Qt dependency scan.
plugin = Path(workpath) / PLUGIN
build_plugin(plugin)
payload = plugin.with_suffix(".so.z")
payload.write_bytes(zlib.compress(plugin.read_bytes()))
data.append((str(payload), "papirus_folder_extras/assets/tray"))

app = Analysis(["../gui.py"], datas=data)
# Keep the host desktop's graphics stack and glibc dependencies together.
app.exclude_system_libraries()
app.binaries = [item for item in app.binaries if not item[0].endswith("/libqtiff.so")]
exe = EXE(PYZ(app.pure), app.scripts, app.binaries, app.datas,
          name="papirus-folder-extras", console=True, upx=False)
