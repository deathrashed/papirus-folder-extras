"""Build a complete, independently selectable Papirus icon theme."""
import json
import os
import re
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from .artwork import tag
from .install_app import data_home
from .installation import theme_index


def theme_name(value):
    if value and value.isprintable() and not any(c in value for c in "/\\,"):
        suffix = re.sub(r"^papirus(?:[ -]+|$)", "", value.strip(), flags=re.IGNORECASE)
        name = "Papirus " + " ".join(suffix.split())
        if any(c.isalnum() for c in suffix) and len(name.encode()) <= 240:
            return name
    raise ValueError("Enter a name with a letter or number and no slashes or commas.")


def default_variant(base):
    inherits = theme_index(base).get("Icon Theme", "Inherits", fallback="")
    if inherits.startswith("breeze-dark,"):
        return "dark"
    if inherits.startswith("breeze,"):
        return "light"
    return "light" if "light" in (base.name + "," + inherits).lower() else "dark"


def theme_roots(base):
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    roots = [base.parent, data_home() / "icons", Path.home() / ".icons"]
    roots.extend(Path(d) / "icons" for d in system.split(":") if d)
    return roots


def variant_path(base, mode):
    name = "Papirus-" + mode.title()
    for root in theme_roots(base):
        path = root / name
        if (path / "index.theme").is_file() and (path / "48x48/apps").is_dir():
            return path.resolve()
    raise ValueError(f"Install the full {name} icon theme before saving this variant.")


def scalable_trash(base):
    """Find custom Trash artwork in the base or its inherited Places overlays."""
    roots = theme_roots(base)
    pending = [base]
    seen = set()
    icons = {}
    missing = {"user-trash.svg", "user-trash-full.svg"}
    while pending and missing:
        theme = pending.pop()
        if theme in seen:
            continue
        seen.add(theme)
        index = theme_index(theme)
        places = [section for section in index if section.count("/") == 1
                  and section.endswith("/places") and section != "pfe/places"]
        for name in tuple(missing):
            path = theme / "scalable/places" / name
            if "scalable/places" in places and path.is_file():
                if not path.resolve().is_relative_to(theme.resolve()) or ET.parse(path).getroot().tag != tag("svg"):
                    raise ValueError(f"Invalid custom Trash icon: {path}")
                icons[name] = path
                missing.remove(name)
            elif any((theme / section / name).is_file() for section in places):
                # Keep the chosen variant's own fixed-size artwork ahead of fallback themes.
                missing.remove(name)
        for parent in reversed(index.get("Icon Theme", "Inherits", fallback="").split(",")):
            parent = parent.strip()
            if parent in ("", ".", "..") or Path(parent).name != parent:
                continue
            for root in roots:
                if (root / parent / "index.theme").is_file():
                    pending.append(root / parent)
                    break
    return icons


def copy_trash(staging, index, icons):
    # A fixed-size Papirus icon wins over a scalable fallback in desktop lookups.
    places = {(staging / section).resolve() for section in index
              if section.count("/") == 1 and section.endswith("/places")}
    for directory in places:
        if not directory.is_relative_to(staging):
            raise ValueError(f"Invalid Places directory: {directory}")
        directory.mkdir(parents=True, exist_ok=True)
        for name, source in icons.items():
            target = directory / name
            target.unlink(missing_ok=True)
            copyfile(source, target)
    for name, source in icons.items():
        for alias in source.parent.glob("*trash*.svg"):
            if alias.is_symlink() and alias.readlink() == Path(name):
                target = staging / "scalable/places" / alias.name
                if not target.exists() and not target.is_symlink():
                    target.symlink_to(name)


def new_theme_index(name, template, sizes):
    config = theme_index(template)
    if not config.has_option("Icon Theme", "Directories"):
        raise ValueError(f"Invalid Papirus theme index in {template}")
    header = config["Icon Theme"]
    for key in list(header):
        if key.startswith("Name[") or key == "Hidden":
            del header[key]
    header.update(Name=name, Example="folder", FollowsColorScheme="true")
    for size in sizes:
        section = f"{size}/places"
        field = "ScaledDirectories" if size.endswith("@2x") else "Directories"
        entries = header.get(field, "").strip(",").split(",")
        if section not in entries:
            header[field] = ",".join(filter(None, [*entries, section]))
        if section in config:
            continue
        config[section] = {
            "Context": "Places", "Size": "48" if size == "scalable" else size.split("x")[0],
            "Type": "Scalable" if size == "scalable" else "Fixed",
        }
        if size == "scalable":
            config[section].update(MinSize="16", MaxSize="512")
        elif size.endswith("@2x"):
            config[section]["Scale"] = "2"
    return config


def copy_variant(template, staging):
    shared = template.parent / "Papirus"
    aliases = []

    def copy(source, target, tree):
        if source.is_symlink():
            link = source.readlink()
            resolved = Path(os.path.abspath(source.parent / link))
            if not link.is_absolute() and resolved.is_relative_to(tree):
                # Moving a shared subtree can redirect a relative link to different variant artwork.
                if tree == shared and ".." in link.parts and source.is_file():
                    original = source.resolve(strict=True)
                    if not original.is_relative_to(shared.resolve()):
                        raise ValueError(f"Unexpected link outside Papirus: {source}")
                    if (template / resolved.relative_to(shared)).resolve() != original:
                        copyfile(original, target)
                        return
                target.symlink_to(link)
                aliases.append(target)
                return
            # Dark and Light share whole directories at the same path in Papirus.
            if tree == template and resolved == shared / source.relative_to(template):
                if not resolved.resolve(strict=True).is_relative_to(shared.resolve()):
                    raise ValueError(f"Unexpected link outside Papirus: {source}")
                copy(resolved, target, shared)
                return
            if tree == template and link.is_absolute() and source.suffix == ".svg":
                for mode in ("Dark", "Light"):
                    for root in theme_roots(template):
                        variant = root / ("Papirus-" + mode)
                        if (link == variant / source.relative_to(template) and (variant / "index.theme").is_file()
                                and link.resolve(strict=True).is_relative_to(variant.resolve())):
                            copyfile(link, target)
                            return
            raise ValueError(f"Unexpected link outside the Papirus theme: {source}")
        if source.is_dir():
            target.mkdir()
            for child in source.iterdir():
                if source == template and child.name in ("index.theme", "icon-theme.cache", ".papirus-folder-extras.json"):
                    continue
                copy(child, target / child.name, tree)
        elif source.is_file():
            copyfile(source, target)
        else:
            raise ValueError(f"Missing or unsupported Papirus file: {source}")

    copy(template, staging, template)
    for alias in aliases:
        if not alias.exists() or not alias.resolve().is_relative_to(staging):
            raise ValueError(f"Broken or external Papirus link: {alias.relative_to(staging)}")


def save_theme(root, template, index, planned, ink, trash, base):
    from .overrides import carry_over

    root = root.resolve()
    if root.is_relative_to(template) or root.is_relative_to(template.parent / "Papirus"):
        raise ValueError("Choose a destination outside the Papirus source theme.")
    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".papirus-", dir=root.parent) as temporary:
        staging = Path(temporary) / root.name
        copy_variant(template, staging)
        for path, svg in planned.items():
            destination = staging / path.relative_to(root)
            if not destination.parent.resolve().is_relative_to(staging):
                raise ValueError(f"Refusing to write outside the new theme: {destination}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Replace the default alias without writing through it into a named colour.
            destination.unlink(missing_ok=True)
            destination.write_text(svg, encoding="utf-8")
        copy_trash(staging, index, trash)
        with (staging / "index.theme").open("x", encoding="utf-8") as stream:
            index.write(stream, space_around_delimiters=False)
        (staging / ".papirus-folder-extras.json").write_text(json.dumps({"ink": ink}), encoding="utf-8")
        carry_over(base, staging)
        staging.rename(root)
