"""Resolve theme destinations and protect icons owned by other sources."""
import os
import re
from configparser import ConfigParser
from html import unescape
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

SIZES = tuple(f"{n}x{n}{scale}" for n in (22, 24, 32, 48, 64) for scale in ("", "@2x")) + ("scalable",)
SMALL_SIZES = ("16x16", "16x16@2x")
MARK = "Papirus Folder Extras | managed"
SOURCE = re.compile(rb' data-pfe-source="([a-z0-9_:-]+)"')
LABEL = re.compile(rb' data-pfe-name="([^"]+)"')


def custom_stem(name):
    if isinstance(name, str) and name.isprintable() and len(name) <= 72 and "/" not in name and "\\" not in name:
        slug = re.sub(r"[\W_]+", "-", name.lower()).strip("-")
        if slug and len(slug.encode()) <= 240:
            return "folder-" + slug
    raise ValueError("Invalid folder name. Use up to 72 characters including a letter or number and no slashes.")


def theme_index(path):
    config = ConfigParser(interpolation=None, strict=False)
    config.optionxform = str
    config.read(path / "index.theme", encoding="utf-8")
    return config


def install_folders(theme):
    index = theme_index(theme)
    declared = ",".join(index.get("Icon Theme", field, fallback="") for field in ("Directories", "ScaledDirectories"))
    declared = {entry.strip() for entry in declared.split(",") if entry.strip()}
    return {size: theme / size / "places" for size in SIZES + SMALL_SIZES
            if (size + "/places" in declared and index.has_section(size + "/places")) or
            (not declared and (theme / size / "places").is_dir())}


def small_folders(theme, directories):
    sizes = SMALL_SIZES if any(size.endswith("@2x") for size in directories) else ("16x16",)
    return {size: theme / size / "places" for size in sizes}


def install_plan(theme):
    directories = install_folders(theme)
    if not directories.keys() & set(SIZES):
        raise ValueError("The target has no matching Places directories")
    additions = small_folders(theme, directories)
    missing = [size for size in additions if size not in directories]
    directories.update(additions)
    index = theme_index(theme)
    declared = index.get("Icon Theme", "Directories", fallback="")
    if not missing or not declared:
        return directories, None

    # Overlay themes often register 16x16/actions only. Preserve comments and unrelated sections.
    path = theme / "index.theme"
    if path.is_symlink():
        raise ValueError(f"Refusing to replace a linked theme index: {path}")
    original = path.read_bytes()
    newline = "\r\n" if b"\r\n" in original else "\n"
    text = original.decode()
    for size in missing:
        section = size + "/places"
        field = "ScaledDirectories" if size.endswith("@2x") and index.has_option(
            "Icon Theme", "ScaledDirectories") else "Directories"
        entries = index["Icon Theme"][field]
        if index.has_section(section) or section in entries.split(",") or "\n" in entries:
            raise ValueError(f"Check the existing {section} registration in {path}")
        updated = entries.rstrip(",") + ("," if entries else "") + section
        text, count = re.subn(rf"^({field}[ \t]*=[ \t]*){re.escape(entries)}[ \t]*(?=\r?$)",
                              lambda m, value=updated: m[1] + value,
                              text, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"Cannot safely update {field} in {path}")
        index["Icon Theme"][field] = updated
        lines = ["", f"[{section}]", "Context=Places", "Size=16", "Type=Fixed"]
        if size.endswith("@2x"):
            lines.append("Scale=2")
        text += newline.join(lines) + newline
    return directories, (original, text.encode())


def places_directories(root, directories):
    unique = {}
    for size, directory in directories.items():
        resolved = directory.resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise ValueError(f"Refusing to write outside the target: {directory}")
        if (unique.setdefault(resolved, size) in SMALL_SIZES) != (size in SMALL_SIZES):
            raise ValueError(f"Small and full-size icons share a directory: {directory}")
    return unique


def managed_info(path):
    if path.is_symlink() or not path.is_file():
        return None, ""
    with path.open("rb") as stream:
        header = stream.read(2048)
    opening, _, content = header.partition(b">")
    if not content.lstrip().startswith(f"<!-- {MARK} -->".encode()):
        return None, ""
    match = SOURCE.search(opening)
    label = LABEL.search(opening)
    return (match[1].decode() if match else "", unescape(label[1].decode(errors="replace")) if label else "")


def managed_source(path):
    return managed_info(path)[0]


def destinations(directories, planned, stem, source, fallback=None):
    def conflict(path):
        if path in planned or path.is_symlink():
            return True
        return path.exists() and managed_source(path) != source

    paths = {directory / (stem + ".svg"): size for directory, size in directories.items()}
    for path in paths:
        if conflict(path):
            if fallback:
                return destinations(directories, planned, fallback, source)
            raise ValueError(f"Would overwrite an existing icon: {path}")
    return paths


def installed_icons(theme):
    if not theme:
        return {}
    directories = places_directories(theme, install_folders(theme))
    icons = {}
    for directory in sorted(directories, key=lambda d: directories[d] not in ("48x48", "scalable")):
        for path in directory.glob("folder-*.svg"):
            if path.stem not in icons:
                source, label = managed_info(path)
                if source is not None:
                    icons[path.stem] = (path, source, label)
    return icons


def change_icons(theme, selected, *, name=None, duplicate=False, edit=None, remove=False):
    """Apply an Installed action to the same managed icon in every declared size."""
    batch = remove or (edit is not None and name is None)
    if not selected or (not batch and len(selected) != 1) or (duplicate and not name):
        raise ValueError("Choose an installed icon and a valid name.")
    current = installed_icons(theme)
    directories = places_directories(theme, install_folders(theme))
    originals, writes = {}, {}
    for stem, info in selected.items():
        if stem not in current or current[stem] != info:
            raise ValueError("The installed icon changed. Refresh the theme and try again.")
        _, source, label = info
        new_stem = custom_stem(name) if name is not None else stem
        for directory, size in directories.items():
            path = directory / (stem + ".svg")
            target = directory / (new_stem + ".svg")
            if (duplicate or target != path) and (target.exists() or target.is_symlink()):
                raise ValueError(f"Would overwrite an existing icon: {target}")
            if not path.exists() and not path.is_symlink():
                continue
            if managed_info(path) != (source, label):
                raise ValueError(f"Refusing to change a link, stock icon or different source: {path}")
            data = path.read_bytes()
            if not duplicate:
                originals[path] = data
            if not remove:
                parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
                root = ET.fromstring(data, parser)
                if name is not None:
                    root.set("data-pfe-name", name)
                if edit and size not in SMALL_SIZES:
                    edit(root)
                writes[target] = ET.tostring(root, encoding="utf-8") + b"\n"
    commit_changes(theme, originals, writes)
    return None if remove else new_stem


def commit_changes(theme, originals, writes, index_change=None):
    if index_change:
        originals[theme / "index.theme"], writes[theme / "index.theme"] = index_change
    # Stage every size before touching the theme. Hard links create destinations exclusively.
    with TemporaryDirectory(dir=theme, prefix=".pfe-") as temp:
        staged, backups, created = {}, {}, []
        for index, (target, data) in enumerate(writes.items()):
            target.parent.mkdir(parents=True, exist_ok=True)
            staged[target] = Path(temp) / f"new-{index}"
            staged[target].write_bytes(data)
            if target in originals:
                staged[target].chmod(target.stat().st_mode & 0o777)
        try:
            for index, (path, data) in enumerate(originals.items()):
                if path.is_symlink() or path.read_bytes() != data:
                    raise ValueError(f"Icon changed while editing: {path}")
                backups[path] = path.rename(Path(temp) / f"old-{index}")
            for target, file in staged.items():
                os.link(file, target)
                created.append(target)
        except BaseException:
            for path in created:
                path.unlink(missing_ok=True)
            for path, backup in backups.items():
                backup.rename(path)
            raise
