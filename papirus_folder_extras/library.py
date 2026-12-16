"""Check and maintain Papirus themes outside the GUI thread."""
import os
import subprocess
import sys
import tarfile
from configparser import Error as ConfigError
from datetime import datetime
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from .artwork import theme_artwork
from .installation import (
    SIZES,
    install_folders,
    installed_icons,
    small_folders,
    theme_index,
)
from .overrides import CONTEXTS, entries
from .theme import copy_variant, default_variant, variant_path

METADATA = ".papirus-folder-extras.json"


def complete(theme):
    return (theme / "48x48/apps").is_dir() and bool(theme_index(theme).get("Icon Theme", "Directories", fallback=""))


def create(base, target, variant, name=None):
    _, design, colours, ink = theme_artwork(base)
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.extend(["-B", "-m", "papirus_folder_extras"])
    result = subprocess.run([*command, "--generate", "--base-theme", str(base), "--save-theme", str(target),
                             "--theme-name", name or target.name, "--theme-variant", variant,
                             "--palette", *colours, ink, "--design", design],
                            cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, check=False)
    if result.returncode:
        raise ValueError(result.stderr.strip().splitlines()[-1] if result.stderr else "Could not create the theme.")


def duplicate(base, target):
    if target.exists() or target.is_symlink() or target.resolve().is_relative_to(base.resolve()):
        raise ValueError("Choose a new theme name.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent, prefix=".pfe-") as tmp:
        staging = Path(tmp) / "copy"
        copy_variant(base.resolve(), staging)
        index = theme_index(base)
        header = index["Icon Theme"]
        for key in list(header):
            if key.startswith("Name[") or key == "Hidden":
                del header[key]
        header["Name"] = target.name
        with (staging / "index.theme").open("x") as stream:
            index.write(stream, space_around_delimiters=False)
        metadata = base / METADATA
        if metadata.is_file() and not metadata.is_symlink():
            copyfile(metadata, staging / METADATA)
        staging.rename(target)


def rebuild(theme):
    """Rebase app-created themes, retaining the previous directory for recovery."""
    if theme.is_symlink() or not (theme / METADATA).is_file() or (theme / METADATA).is_symlink():
        raise ValueError("Create a theme with this app before updating it.")
    with TemporaryDirectory(dir=theme.parent, prefix=".pfe-") as tmp:
        stage = Path(tmp) / "rebuilt"
        create(theme, stage, default_variant(theme), theme.name)
        lost = installed_icons(theme).keys() - installed_icons(stage).keys()
        if lost:
            raise ValueError("Update would lose installed icons: " + ", ".join(sorted(lost)))
        backup = theme.parent / ".pfe-backups"
        if backup.is_symlink():
            raise ValueError("Refusing a linked backup directory.")
        backup.mkdir(exist_ok=True)
        previous = backup / (datetime.now().strftime("%Y%m%d-%H%M%S-%f-") + theme.name)
        theme.rename(previous)
        try:
            stage.rename(theme)
        except BaseException:
            previous.rename(theme)
            raise
        return previous


def health(theme):
    theme = theme.resolve()
    try:
        index = theme_index(theme)
    except (ConfigError, UnicodeError) as error:
        return [f"Invalid index.theme · {error}"]
    issues = []
    if not index.has_section("Icon Theme") or not index.get("Icon Theme", "Name", fallback=""):
        issues.append("Missing theme name in index.theme")
    sections = entries(index)
    for group in CONTEXTS:
        section = "pfe/" + group
        if section not in sections and any((theme / section).glob("*.svg")):
            issues.append(f"Missing registration · {section}")
    if not sections:
        issues.append("No registered icon directories")
    try:
        managed = (theme / METADATA).is_file()
        stock = variant_path(theme, default_variant(theme)) if managed and (complete(theme) or "48x48/apps" in index) else None
    except ValueError:
        stock = None
        issues.append("Papirus variant unavailable for comparison")
    if stock:
        for section in set(entries(theme_index(stock))) - set(sections):
            issues.append(f"Missing registration · {section}")
    seen = set()
    for section in sections:
        if Path(section).is_absolute() or ".." in Path(section).parts:
            issues.append(f"Unsafe directory · {section}")
            continue
        if not index.has_section(section) or not index.get("Icon Theme", "Directories", fallback=""):
            issues.append(f"Missing index section · {section}")
        directory = theme / section
        if not directory.is_dir():
            issues.append(f"Missing directory · {section}")
            continue
        if directory.resolve() in seen:
            continue
        seen.add(directory.resolve())
        if stock and (stock / section).is_dir():
            for item in (stock / section).iterdir():
                if item.suffix != ".svg":
                    continue
                icon = directory / item.name
                if not icon.exists():
                    issues.append(f"Missing icon · {section}/{item.name}")
                elif icon.is_symlink() and item.is_symlink() and icon.readlink() != item.readlink():
                    issues.append(f"Unexpected alias · {section}/{item.name}")
    for path in theme.rglob("*"):
        if path.is_symlink():
            try:
                target = path.resolve(strict=True)
            except (OSError, RuntimeError):
                issues.append(f"Broken link · {path.relative_to(theme)}")
                continue
            if not target.is_relative_to(theme) and not (
                    theme.name in ("Papirus-Light", "Papirus-Dark") and target.is_relative_to(theme.parent / "Papirus")):
                issues.append(f"External link · {path.relative_to(theme)}")
        elif path.suffix == ".svg" and path.is_file():
            try:
                if ET.parse(path).getroot().tag.split("}")[-1] != "svg":
                    raise ValueError
            except (ET.ParseError, ValueError):
                issues.append(f"Invalid SVG · {path.relative_to(theme)}")
    try:
        icons = installed_icons(theme)
        sizes = install_folders(theme)
        if managed and not stock:
            for size in sizes.keys() & set(SIZES):
                for name in ("user-home.svg", "user-desktop.svg"):
                    if not (sizes[size] / name).is_file():
                        issues.append(f"Missing local palette icon · {size}/places/{name}")
        sizes.update(small_folders(theme, sizes))
        for name in icons:
            for size in sizes:
                if not (theme / size / "places" / (name + ".svg")).is_file():
                    issues.append(f"Missing size · {size}/places/{name}.svg")
    except ValueError as error:
        if theme.name not in ("Papirus-Dark", "Papirus-Light"):
            issues.append(str(error))
    return sorted(set(issues))


def export(theme, archive):
    """Publish only theme files, never following links outside the packaged root."""
    if archive.exists() or archive.is_symlink() or archive.resolve().is_relative_to(theme.resolve()):
        raise ValueError("Choose an unused archive filename outside the theme.")
    with TemporaryDirectory(dir=archive.parent, prefix=".pfe-") as tmp:
        root = Path(tmp) / theme.name
        if complete(theme):
            duplicate(theme, root)
        else:
            create(theme, Path(tmp) / "complete", default_variant(theme), theme.name)
            (Path(tmp) / "complete").rename(root)
        output = Path(tmp) / "archive.tar.gz"
        with tarfile.open(output, "w:gz", compresslevel=5) as bundle:
            for path in [root, *sorted(root.rglob("*"))]:
                if not (path.is_dir() or path.suffix in (".svg", ".png", ".xpm") or path.name in ("index.theme", METADATA)):
                    continue
                info = bundle.gettarinfo(str(path), str(path.relative_to(tmp)))
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                if info.isfile():
                    with path.open("rb") as stream:
                        bundle.addfile(info, stream)
                else:
                    bundle.addfile(info)
        os.link(output, archive)
