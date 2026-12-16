"""Read Plasma StatusNotifier items and save per-theme replacement rules."""
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtGui import QImage

from .overrides import ICON_NAME, replace_icon

WATCHER = "org.kde.StatusNotifierWatcher"
RULES = "pfe/tray.json"
SHA1 = re.compile(r"[a-f0-9]{40}")


@dataclass
class Item:
    title: str
    icon: str
    image: QImage
    role: str = "Normal"
    status: str = ""

    @property
    def kind(self):
        if self.icon.startswith("/"):
            return "File"
        return "Theme" if ICON_NAME.fullmatch(self.icon) else "Embedded"

    @cached_property
    def fingerprint(self):
        if self.kind == "Theme" or self.image.isNull():
            return ""
        # Match the widget’s first QIcon pixmap in native ARGB32 order.
        pixmap = self.image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        image = pixmap.convertToFormat(QImage.Format.Format_ARGB32)
        return hashlib.sha1(image.constBits(), usedforsecurity=False).hexdigest()

    @property
    def app_key(self):
        return "pfe-tray-" + re.sub("[^a-z0-9]+", "-", self.title.lower()).strip("-")[:100]

    @property
    def key(self):
        if self.kind == "Theme":
            return self.icon
        return f"{self.app_key}-{self.fingerprint}" if self.fingerprint else self.app_key


def property_value(service, path, interface, prop):
    result = subprocess.run(["busctl", "--user", "--json=short", "--timeout=1s", "get-property", "--",
                             service, path, interface, prop], capture_output=True, timeout=3, check=False)
    if result.returncode:
        raise ValueError("No Plasma tray watcher is available on the session bus.")
    return json.loads(result.stdout)["data"]


def discover():
    ids = property_value(WATCHER, "/StatusNotifierWatcher", WATCHER, "RegisteredStatusNotifierItems")
    result = []
    for item in ids:
        service, _, path = item.partition("/")

        def read(prop, default="", service=service, path=path):
            try:
                return property_value(service, "/" + (path or "StatusNotifierItem"), "org.kde.StatusNotifierItem", prop)
            except (ValueError, KeyError, subprocess.TimeoutExpired):
                return default

        title = read("Id") or read("Title")
        if not title:
            continue
        status = read("Status")
        for role in ("Normal", "Attention", "Overlay"):
            prefix = "" if role == "Normal" else role
            name = read(prefix + "IconName")
            image = QImage()
            if name.startswith("/") and Path(name).is_file():
                image.load(name)
            if image.isNull():
                for w, h, pixels in read(prefix + "IconPixmap", []):
                    if 0 < w <= 512 and 0 < h <= 512 and len(pixels) == 4 * w * h:
                        # StatusNotifier transmits ARGB in network byte order.
                        data = bytearray(pixels)
                        for i in range(4):
                            data[i::4] = bytes(pixels[(i + 1) % 4::4])
                        image = QImage(data, w, h, QImage.Format.Format_RGBA8888).copy()
                        break
            if name or not image.isNull() or role == "Normal":
                result.append(Item(title, name, image, role, status))
    return result


def rules(theme):
    path = theme / RULES
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Cannot use a linked rule file.")
    values = json.loads(path.read_text()) if path.is_file() else []
    if not isinstance(values, list) or any(not isinstance(v, dict) or
            not all(isinstance(v.get(k), str) for k in ("description", "match", "icon")) for v in values):
        raise ValueError("Invalid saved tray rules.")
    return values


def write_rules(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Choose a regular file for the rules.")
    with NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as stream:
        json.dump(values, stream, indent=2, ensure_ascii=False)
    Path(stream.name).replace(path)


def replace(theme, icon, title, data, *, fingerprint=None):
    if data is not None and (not title.isprintable() or not title.strip()):
        raise ValueError("Choose a valid application name.")
    if fingerprint is not None and not SHA1.fullmatch(fingerprint):
        raise ValueError("Enter a 40-character icon SHA1.")
    match = fingerprint or "^" + re.escape(title) + "$"
    values = [v for v in rules(theme) if v["icon"] != icon
              and (data is None or v["description"] != title or v["match"] != match)]
    if data is not None:
        values.append({"description": title, "enabled": True, "match": match, "icon": icon})
    replace_icon(theme, "panel", icon, data, tray_rules=json.dumps(values, indent=2).encode())


def export_rules(theme, path):
    new = {rule["match"]: rule for rule in rules(theme)}
    old = json.loads(path.read_text()) if path.exists() else []
    if not isinstance(old, list) or any(not isinstance(v, dict) for v in old):
        raise ValueError("Choose a Panel Colorizer rules file.")
    # The first matching rule wins. Specific images must precede any app-wide match.
    specific = [v for key, v in new.items() if SHA1.fullmatch(key)]
    existing = [v for v in old if v.get("match") not in new]
    fallback = [v for key, v in new.items() if not SHA1.fullmatch(key)]
    write_rules(path, specific + existing + fallback)


def colorizer_file():
    # Panel Colorizer imports from HomeLocation even with a custom XDG_CONFIG_HOME.
    return Path.home() / ".config/panel-colorizer/trayIconReplacements.json"
