"""Theme-local System and Tray replacements, leaving original artwork intact."""
import io
import os
import re
from configparser import ConfigParser, Error
from pathlib import Path
from shutil import copyfile
from xml.etree import ElementTree as ET

from .install_app import data_home
from .installation import commit_changes, theme_index
from .theme import theme_roots

CONTEXTS = {"places": "Places", "devices": "Devices", "panel": "Status", "apps": "Applications"}
SYSTEM = {
    "Home": ("places", "user-home"),
    "Desktop": ("places", "user-desktop"),
    "Trash · Empty": ("places", "user-trash"),
    "Trash · Full": ("places", "user-trash-full"),
    "Computer": ("devices", "computer"),
    "Network": ("devices", "network-server"),
    "Hard Drive": ("devices", "drive-harddisk"),
    "Removable Drive": ("devices", "drive-removable-media"),
    "Optical Drive": ("devices", "drive-optical"),
    "Documents": ("places", "folder-documents"),
    "Downloads": ("places", "folder-download"),
    "Music": ("places", "folder-music"),
    "Pictures": ("places", "folder-pictures"),
    "Videos": ("places", "folder-video"),
    "Public": ("places", "folder-publicshare"),
    "Templates": ("places", "folder-templates"),
}
ALIASES = {"user-home": ("folder-home", "home"), "user-desktop": ("folder-desktop", "desktop"),
           "folder-download": ("folder-downloads",), "folder-video": ("folder-videos",),
           "user-trash": ("trashcan_empty",), "user-trash-full": ("trashcan_full",)}
ICON_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]{0,199}")


def entries(index):
    return [item.strip() for field in ("Directories", "ScaledDirectories")
            for item in index.get("Icon Theme", field, fallback="").split(",") if item.strip()]


def icon_path(theme, group, name):
    if not theme or group not in CONTEXTS or not ICON_NAME.fullmatch(name):
        return None
    pending, seen = [theme], set()
    roots = theme_roots(theme)
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        index = theme_index(current)
        sizes = ("22x22", "24x24", "16x16") if group == "panel" else ("48x48", "64x64", "32x32")
        sections = [f"pfe/{group}", f"scalable/{group}", *(f"{s}/{group}" for s in sizes)]
        sections.extend(s for s in entries(index) if s.endswith("/" + group) and "/symbolic/" not in s)
        for section in sections:
            if ".." not in Path(section).parts and not section.startswith("/"):
                path = current / section / (name + ".svg")
                if path.is_file():
                    return path
        for parent in reversed(index.get("Icon Theme", "Inherits", fallback="").split(",")):
            parent = parent.strip()
            if not parent or parent in (".", "..") or Path(parent).name != parent:
                continue
            for root in roots:
                if (root / parent / "index.theme").is_file():
                    pending.append(root / parent)
                    break
    return None


def validate_svg(data):
    from .generate import external_mark

    if len(data) > 4 * 1024 * 1024:
        raise ValueError("Choose an SVG smaller than 4 MiB.")
    try:
        external_mark(data)
    except (ET.ParseError, KeyError, ValueError, TypeError) as error:
        raise ValueError(f"Invalid SVG: {error}") from error


def replace_icon(theme, group, name, data, *, tray_rules=None):
    if group not in CONTEXTS or not ICON_NAME.fullmatch(name):
        raise ValueError("Choose a valid icon name.")
    if data is not None:
        validate_svg(data)
    section = "pfe/" + group
    folder = theme / section
    path = theme / "index.theme"
    if (theme.is_symlink() or path.is_symlink() or (theme / "pfe").is_symlink() or folder.is_symlink()
            or not path.is_file()):
        raise ValueError("Choose a writable user theme without linked override directories.")
    before = path.read_bytes()
    index = theme_index(theme)
    header = index["Icon Theme"]
    names = (name, *ALIASES.get(name, ())) if group == "places" else (name,)
    originals, writes = {}, {}
    for key in names:
        target = folder / (key + ".svg")
        if target.is_symlink():
            raise ValueError(f"Refusing to overwrite a linked override: {target}")
        if target.exists():
            originals[target] = target.read_bytes()
        if data is not None:
            writes[target] = data
    dirs = [s.strip() for s in header.get("Directories", "").split(",") if s.strip() and s.strip() != section]
    if tray_rules is not None:
        rules = theme / "pfe/tray.json"
        if rules.is_symlink():
            raise ValueError("Cannot use a linked rule file.")
        if rules.exists():
            originals[rules] = rules.read_bytes()
        writes[rules] = tray_rules
    if data is None and not originals:
        return
    if data is None and not any(p not in originals for p in folder.glob("*.svg")):
        index.remove_section(section)
    else:
        dirs.insert(0, section)
        index[section] = {"Context": CONTEXTS[group], "Type": "Scalable", "MinSize": "1", "MaxSize": "1024",
                          "Size": "22" if group == "panel" else "48"}
    header["Directories"] = ",".join(dirs)
    stream = io.StringIO()
    index.write(stream, space_around_delimiters=False)
    commit_changes(theme, originals, writes, (before, stream.getvalue().encode()))


def carry_over(base, target):
    for group in CONTEXTS:
        folder = base / "pfe" / group
        if not folder.is_dir():
            continue
        if not folder.resolve().is_relative_to(base.resolve()):
            raise ValueError("External override directory.")
        for path in folder.glob("*.svg"):
            if path.is_symlink():
                raise ValueError(f"Unexpected linked override: {path}")
            replace_icon(target, group, path.stem, path.read_bytes())
    rules = base / "pfe/tray.json"
    if rules.is_file() and not rules.is_symlink() and not rules.parent.is_symlink():
        (target / "pfe").mkdir(exist_ok=True)
        copyfile(rules, target / "pfe/tray.json")


def applications():
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    found = {}
    for root in [data_home(), *(Path(d) for d in system.split(":") if d)]:
        for path in (root / "applications").glob("*.desktop"):
            if path.name in found:
                continue
            entry = ConfigParser(interpolation=None, strict=False)
            try:
                entry.read(path, encoding="utf-8")
                item = entry["Desktop Entry"]
                if item.getboolean("Hidden", False) or item.getboolean("NoDisplay", False):
                    found[path.name] = None
                elif item.get("Icon"):
                    found[path.name] = item.get("Name", path.stem), item["Icon"]
            except (KeyError, Error, ValueError):
                continue
    return sorted({item for item in found.values() if item}, key=lambda item: item[0].casefold())
