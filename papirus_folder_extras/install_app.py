"""Register Papirus Folder Extras as a desktop application for the current user."""
import os
import re
import sys
from importlib.util import find_spec
from pathlib import Path
from shutil import copyfile

APP_ID = "net.local.papirus-folder-extras"
FLATPAK_ID = "io.github.deathrashed.PapirusFolderExtras"
APP_NAME = "Papirus Folder Extras"
ROOT = Path(__file__).resolve().parent
APP_ICON = ROOT / "assets" / "icon.svg"


def data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")


def in_flatpak():
    return os.environ.get("FLATPAK_ID") == FLATPAK_ID


def icon_home():
    if in_flatpak():
        return Path(os.environ.get("HOST_XDG_DATA_HOME") or Path.home() / ".local/share") / "icons"
    return data_home() / "icons"


def desktop_argument(argument):
    # Escape once for Exec's argument parser and again for the desktop value.
    argument = re.sub(r'(["\x60$\\])', r'\\\1', str(argument).replace("%", "%%"))
    return '"' + argument.replace("\\", "\\\\") + '"'


def main():
    if in_flatpak():
        print("Flatpak manages the application launcher.")
        return
    if find_spec("PySide6") is None:
        sys.exit("Install PySide6 in this Python environment before registering the app.")
    desktop = data_home() / "applications" / f"{APP_ID}.desktop"
    icon = data_home() / "icons" / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg"
    executable = desktop_argument(sys.executable)
    if getattr(sys, "frozen", False):
        # The AppImage mount disappears when the process exits.
        mount = os.environ.get("APPDIR")
        if mount and os.environ.get("APPIMAGE") and Path(sys.executable).is_relative_to(mount):
            executable = desktop_argument(os.environ["APPIMAGE"])
    else:
        launcher = ROOT.parent / "gui.py"
        checkout = launcher.is_file() and (ROOT.parent / "pyproject.toml").is_file()
        executable += " -B " + (desktop_argument(launcher) if checkout else "-m papirus_folder_extras")
    desktop.parent.mkdir(parents=True, exist_ok=True)
    icon.parent.mkdir(parents=True, exist_ok=True)
    copyfile(APP_ICON, icon)
    desktop.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "Comment=Browse, recolour and install Papirus folder icons\n"
        f"Exec={executable}\n"
        f"Icon={APP_ID}\n"
        f"StartupWMClass={APP_ID}\n"
        "StartupNotify=true\n"
        "Terminal=false\n"
        "Categories=Settings;DesktopSettings;\n"
        "Keywords=Papirus;Folders;Icons;Themes;\n",
        encoding="utf-8",
    )
    print(f"Registered {APP_NAME}: {desktop}")


if __name__ == "__main__":
    main()
