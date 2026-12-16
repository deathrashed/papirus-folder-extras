"""Add vector emblems to an installed Papirus-compatible folder icon."""
import argparse
import json
import math
import re
import sys
from configparser import Error as ConfigError
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree as ET

from .artwork import (
    DEFAULT_PLACEMENT,
    DEFAULT_THEME,
    DESIGNS,
    HEX,
    SVG,
    base_folders,
    design_base,
    render,
    saved_small_icon,
    small_colour,
    small_icon,
    stock_folders,
    tag,
    theme_artwork,
)
from .installation import (
    MARK,
    SMALL_SIZES,
    commit_changes,
    custom_stem,
    destinations,
    install_plan,
    installed_icons,
    managed_source,
    places_directories,
    small_folders,
)
from .theme import (
    default_variant,
    new_theme_index,
    save_theme,
    scalable_trash,
    theme_name,
    variant_path,
)

ROOT = Path(__file__).resolve().parent
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
SIMPLE_NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
ICONIFY_ID = re.compile(r"[a-z0-9][a-z0-9-]*:[a-z0-9][a-z0-9-]*")


def simple_icon(path):
    root = ET.fromstring(path.read_bytes())
    for node in root:
        if node.tag not in (tag("title"), tag("path")):
            raise ValueError(f"Unexpected shape in {path.name}")
    paths = [node for node in root if node.tag == tag("path")]
    if not paths or root.get("viewBox") != "0 0 24 24":
        raise ValueError(f"Unexpected source geometry in {path.name}")
    badge_root = ET.Element(tag("svg"), {"viewBox": "0 0 48 48"})
    group = ET.SubElement(badge_root, tag("g"), {
        "transform": "translate(15 20) scale(.75)", "fill": "#1D344F"
    })
    for path_node in paths:
        group.append(path_node)
    return ET.tostring(badge_root, encoding="unicode")


def icon_sources(directory, simple):
    return {p.stem if simple else p.stem.removeprefix("folder-"): p
            for p in sorted(directory.glob("*.svg")) if p.is_file()}


def svg_sources(directory, kind):
    if kind == "lobe-icons":
        for subdir in ("packages/static-svg/icons", "icons"):
            if (directory / subdir).is_dir():
                directory /= subdir
                break
    if kind != "thesvg":
        return icon_sources(directory, kind != "curated")
    if (directory / "public/icons").is_dir():
        directory /= "public/icons"
    sources = {}
    for path in sorted(directory.glob("*/*.svg")):
        if not path.is_file():
            continue
        variant = re.sub(r"([A-Z])", r"-\1", path.stem).lower()
        slug = path.parent.name + ("" if variant == "default" else "-" + variant)
        if slug in sources:
            raise ValueError(f"Duplicate theSVG name: {slug}")
        sources[slug] = path
    return sources


def iconify_collection(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not SIMPLE_NAME.fullmatch(data["prefix"]) or not isinstance(data["icons"], dict):
        raise ValueError("Expected an Iconify collection with a valid prefix and icons object.")
    return data


def svg_group(svg, viewbox, viewport):
    x, y, width, height = viewbox
    left, top, dest_width, dest_height = viewport
    sx, sy = dest_width / width, dest_height / height
    aspect = svg.get("preserveAspectRatio", "xMidYMid meet").split()
    if aspect and aspect[0] != "none":
        align = {"Min": 0, "Mid": 0.5, "Max": 1}
        mode = re.fullmatch(r"x(Min|Mid|Max)Y(Min|Mid|Max)", aspect[0])
        sx = sy = (max if "slice" in aspect else min)(sx, sy)
        left += (dest_width - width * sx) * align[mode[1] if mode else "Mid"]
        top += (dest_height - height * sy) * align[mode[2] if mode else "Mid"]
    transform = f"translate({left:g} {top:g}) scale({sx:g} {sy:g}) translate({-x:g} {-y:g})"
    group = ET.Element(tag("g"), {
        key: value for key, value in svg.attrib.items()
        if key not in ("x", "y", "width", "height", "viewBox", "preserveAspectRatio", "version", "transform")
    })
    group.set("transform", " ".join(filter(None, (svg.get("transform"), transform))))
    group.extend(svg)
    return group


def flatten_svg_children(parent, width, height):
    def length(value, reference):
        return float(value[:-1]) * reference / 100 if value.endswith("%") else float(value.removesuffix("px"))

    for index, node in enumerate(parent):
        if node.tag != tag("svg"):
            flatten_svg_children(node, width, height)
            continue
        left = length(node.get("x", "0"), width)
        top = length(node.get("y", "0"), height)
        dest_width = length(node.get("width", "100%"), width)
        dest_height = length(node.get("height", "100%"), height)
        viewbox = node.get("viewBox")
        bounds = (tuple(map(float, re.split(r"[\s,]+", viewbox.strip()))) if viewbox else
                  (0, 0, dest_width, dest_height))
        if min(dest_width, dest_height, *bounds[2:]) <= 0:
            raise ValueError("Invalid nested SVG dimensions.")
        group = svg_group(node, bounds, (left, top, dest_width, dest_height))
        flatten_svg_children(group, *bounds[2:])
        parent[index] = group


def external_mark(source, collection=None):
    if collection is None:
        root = ET.fromstring(source if isinstance(source, bytes) else source.read_bytes())
        if root.tag == "svg":
            for node in root.iter():
                if not node.tag.startswith("{"):
                    node.tag = tag(node.tag)
        if root.tag != tag("svg"):
            raise ValueError("Expected an SVG root element.")
        viewbox = root.attrib.get("viewBox")
        if viewbox:
            x, y, width, height = map(float, re.split(r"[\s,]+", viewbox.strip()))
        if not viewbox or (width == height == 0 and "width" in root.attrib and "height" in root.attrib):
            x = y = 0
            width, height = (float(root.attrib[k].removesuffix("px")) for k in ("width", "height"))
    else:
        icon = collection["icons"][source]
        x, y = (icon.get(axis, 0) for axis in ("left", "top"))
        width, height = (icon.get(dim, collection.get(dim, 16)) for dim in ("width", "height"))
        root = ET.fromstring(f'<svg xmlns="{SVG}">{icon["body"]}</svg>')
    if not all(math.isfinite(n) for n in (x, y, width, height)) or min(width, height) <= 0:
        raise ValueError(f"Invalid SVG dimensions for {source}.")
    for node in root.iter():
        if node.tag in (tag("script"), tag("foreignObject")):
            raise ValueError(f"Unsupported SVG content in {source}.")
        for key, value in node.attrib.items():
            key = key.rsplit("}", 1)[-1].lower()
            if key.startswith("on") or (key == "href" and not value.startswith(("#", "data:image/png;base64,",
                                                                               "data:image/jpeg;base64,"))):
                raise ValueError(f"Unsupported external or interactive SVG reference in {source}.")
        styles = " ".join((*node.attrib.values(), node.text or "")) if node.tag == tag("style") else " ".join(node.attrib.values())
        if "@import" in styles or any(not url.strip(" \"'").startswith("#")
                                      for url in re.findall(r"url\(([^)]*)\)", styles, re.IGNORECASE)):
            raise ValueError(f"Unsupported external SVG stylesheet reference in {source}.")
    scale = 18 / max(width, height)
    mark = ET.Element(tag("svg"), {"viewBox": "0 0 48 48"})
    if collection is not None:
        root.set("fill", "currentColor")
    # Papirus icons also render through Qt's SVG Tiny reader, which skips nested SVG elements.
    flatten_svg_children(root, width, height)
    mark.append(svg_group(root, (x, y, width, height),
                          (24 - width * scale / 2, 29 - height * scale / 2, width * scale, height * scale)))
    return ET.tostring(mark, encoding="unicode")


PREFIXES = {
    "curated": "folder-", "simple-icons": "folder-extra-", "dashboard-icons": "folder-extra-dashboard-",
    "lobe-icons": "folder-extra-lobe-", "thesvg": "folder-extra-thesvg-", "custom-icons": "folder-extra-custom-",
    "iconify-cache": "folder-extra-iconify-", "iconify": "folder-extra-iconify-",
}


class Catalogue:
    def __init__(self, kind, directory):
        self.kind = kind
        self.directory = directory
        self.prefix = PREFIXES[kind]
        self.preserve = kind not in ("curated", "simple-icons", "iconify")
        if kind == "iconify":
            self.collection = iconify_collection(directory)
            self.prefix += self.collection["prefix"] + "-"
            self.sources = dict.fromkeys(sorted(self.collection["icons"]))
        else:
            self.sources = svg_sources(directory, kind)

    def identity(self, slug):
        if self.kind == "iconify":
            return f"iconify:{self.collection['prefix']}:{slug}"
        if self.kind == "iconify-cache":
            return "iconify:" + slug
        return f"{self.kind}:{slug}"

    def stem(self, slug):
        return self.prefix + slug.replace(":", "-")

    def has_colour(self, slug):
        if self.kind in ("simple-icons", "curated"):
            return False
        try:
            if self.kind == "iconify":
                svg = self.collection["icons"][slug]["body"]
            else:
                svg = self.sources[slug].read_text(errors="replace")
        except (OSError, KeyError, TypeError):
            return False
        for value in re.findall(r"(?:fill|stroke|stop-color)\s*[:=]\s*['\"]?#([a-f0-9]{6}|[a-f0-9]{3})\b", svg, re.IGNORECASE):
            step = len(value) // 3
            if len({value[i:i+step].lower() for i in range(0, len(value), step)}) > 1:
                return True
        return False

    def mark(self, slug):
        pattern = ICONIFY_ID if self.kind == "iconify-cache" else NAME if self.kind == "curated" else SIMPLE_NAME
        if not pattern.fullmatch(slug):
            raise ValueError(f"Invalid icon name: {slug}")
        if self.kind == "iconify":
            return external_mark(slug, self.collection)
        path = self.sources[slug]
        if self.kind == "simple-icons":
            return simple_icon(path)
        if self.kind == "curated":
            return path.read_text()
        return external_mark(path)


class SelectedMark(NamedTuple):
    source: str
    stem: str
    alternate: str | None
    label: str
    body: str
    preserve: bool
    monochrome: bool
    placement: list[int] | tuple[int, ...]
    fit: list[float] | None


def selected_marks(opts):
    if opts.batch:
        batches = json.load(sys.stdin)
    elif opts.catalogue:
        kind, directory = opts.catalogue
        batches = [(kind, directory, opts.select)]
    elif opts.save_theme and not opts.select:
        return
    else:
        raise ValueError("Choose a catalogue or pass --custom-icons PATH to use your own SVGs.")
    for kind, directory, slugs in batches:
        catalogue = Catalogue(kind, Path(directory))
        selected = catalogue.sources if slugs is None else sorted(set(slugs))
        unknown = set(selected) - catalogue.sources.keys()
        if unknown:
            raise ValueError("Unknown icon slugs: " + ", ".join(sorted(unknown)))
        for slug in selected:
            try:
                options = slugs[slug] if isinstance(slugs, dict) else DEFAULT_PLACEMENT
                label = options.get("name", "") if isinstance(options, dict) else ""
                monochrome = isinstance(options, dict) and options.get("monochrome") is True
                placement = options.get("placement", DEFAULT_PLACEMENT) if isinstance(options, dict) else options
                fit = options.get("fit") if isinstance(options, dict) else None
                stem = custom_stem(label) if label != "" else catalogue.stem(slug)
                alternate = "folder-extra-" + slug if kind == "curated" and not label and not opts.output else None
                yield SelectedMark(catalogue.identity(slug), stem, alternate, label,
                                   catalogue.mark(slug), catalogue.preserve, monochrome, placement, fit)
            except (OSError, ValueError, KeyError, ET.ParseError) as error:
                raise ValueError(f"{slug}: {error}") from error


def theme_folders(directories, template, template_paths, base_paths, colours, ink, design, marks, text_colour):
    selected = {(mark.source, stem) for mark in marks for stem in (mark.stem, mark.alternate) if stem}
    reserved = set()
    planned = {}
    managed = {}
    for directory, size in directories.items():
        for _, stem in selected:
            existing = template / size / "places" / (stem + ".svg")
            if existing.exists() or existing.is_symlink():
                reserved.add(directory / existing.name)
        if size in SMALL_SIZES:
            continue
        # A Places-only base can omit stock artwork or provide only scalable icons.
        stock = template_paths.get(size, template_paths.get("48x48"))
        base = base_paths.get(size)
        sources = [stock] if stock else []
        if base and (not stock or base.parent.resolve() != stock.parent.resolve()):
            sources.append(base)
        for path in sources:
            for filename, svg in stock_folders(path, colours, ink, design):
                if MARK in svg:
                    if (managed_source(path.with_name(filename)), Path(filename).stem) in selected:
                        continue
                    managed[filename] = svg
                planned[directory / filename] = svg
    for filename, svg in managed.items():
        small = saved_small_icon(ET.fromstring(svg), text_colour)
        for directory, size in directories.items():
            planned.setdefault(directory / filename, small if size in SMALL_SIZES else svg)
    return planned, reserved


def add_small_icons(theme, selected):
    directories, index_change = install_plan(theme)
    destinations = places_directories(theme, directories)
    current = installed_icons(theme)
    colour = small_colour(theme)
    writes = {}
    for stem, info in selected.items():
        if current.get(stem) != info:
            raise ValueError("The installed icon changed. Refresh the theme and try again.")
        path = info[0]
        for directory, size in destinations.items():
            if size not in SMALL_SIZES:
                continue
            target = directory / path.name
            if target.exists() or target.is_symlink():
                continue
            writes[target] = saved_small_icon(ET.parse(path).getroot(), colour).encode()
    count = len(writes)
    if writes or index_change:
        commit_changes(theme, {}, writes, index_change)
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-theme", type=Path, default=DEFAULT_THEME)
    parser.add_argument("--design", choices=DESIGNS, help="Override the base theme's folder design")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--output", type=Path, help="Generate under a distribution directory")
    target.add_argument("--install", type=Path, help="Add icons to an existing user icon theme")
    target.add_argument("--save-theme", type=Path, help="Create a new user icon theme")
    parser.add_argument("--theme-name", help="Display name of the new theme")
    parser.add_argument("--theme-variant", choices=("dark", "light"), help="Papirus variant for the new theme")
    catalogue = parser.add_mutually_exclusive_group()
    catalogue.add_argument("--batch", action="store_true", help="Read catalogue selections as JSON from stdin")
    for kind, help_text in (
        ("simple-icons", "Simple Icons icons directory"),
        ("dashboard-icons", "Dashboard Icons svg directory"),
        ("lobe-icons", "Lobe Icons checkout or static SVG directory"),
        ("thesvg", "theSVG checkout or public/icons directory"),
        ("custom-icons", "Directory of imported SVG emblems"),
        ("iconify", "Iconify collection JSON"),
        ("iconify-cache", "Directory of downloaded Iconify SVGs"),
    ):
        catalogue.add_argument("--" + kind, dest="catalogue", metavar="PATH", help=help_text,
                               type=lambda directory, kind=kind: (kind, directory))
    catalogue.add_argument("--curated-dir", dest="catalogue", type=lambda path: ("curated", path),
                           help=argparse.SUPPRESS)
    parser.add_argument("--select", nargs="*", metavar="SLUG", help="Generate just the named icons")
    parser.add_argument("--ink", choices=("light", "dark"), default="light")
    parser.add_argument("--fixed", action="store_true", help="Keep the chosen Papirus folder colours")
    parser.add_argument("--palette", nargs=3, metavar=("FACE", "TAB", "INK"),
                        help="Use three fixed #RRGGBB colours")
    parser.add_argument("--emblem-colour", metavar="#RRGGBB", help="Set the emblem colour independently")
    parser.add_argument("--check", action="store_true", help="Validate and render in memory")
    opts = parser.parse_args(argv)
    colours = (opts.palette or []) + ([opts.emblem_colour] if opts.emblem_colour else [])
    if any(not HEX.fullmatch(colour) for colour in colours):
        parser.error("Use #RRGGBB for palette and emblem colours.")
    ink = opts.emblem_colour or (opts.palette[2] if opts.palette else
                                "#FFFFFF" if opts.ink == "light" else "#1D344F")
    folder_colours = opts.palette[:2] if opts.palette else None
    try:
        marks = list(selected_marks(opts))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    if not marks and not opts.save_theme:
        parser.error("No valid SVGs found.")
    if opts.install and not (opts.install / "index.theme").is_file():
        parser.error("--install must point to an existing icon theme")
    root = opts.install or opts.output or opts.save_theme
    base_paths = base_folders(opts.base_theme)
    if not base_paths:
        parser.error("No folder.svg found under " + str(opts.base_theme))
    template_paths = {}
    try:
        if opts.save_theme:
            name = theme_name(opts.theme_name)
            if root.name == opts.base_theme.name or root.exists() or root.is_symlink():
                parser.error("Choose an unused theme name and destination.")
            template = variant_path(opts.base_theme, opts.theme_variant or default_variant(opts.base_theme))
            template_paths = base_folders(template)
            _, design, colours, _ = theme_artwork(opts.base_theme)
            folder_colours = folder_colours or colours
            opts.design = opts.design or design
        bases = {size: design_base(path.read_text(), opts.design)
                 for size, path in (template_paths | base_paths).items()}
        if opts.install:
            directories, index_change = install_plan(root)
        else:
            directories = {size: root / size / "places" for size in bases}
            directories.update(small_folders(root, directories))
        if opts.save_theme:
            trash = scalable_trash(opts.base_theme)
            sizes = [*directories, "scalable"] if trash and "scalable" not in directories else directories
            index = new_theme_index(name, template, sizes)
            # The copied @2x aliases already see every write to the corresponding 1x directory.
            directories = {size: path for size, path in directories.items()
                           if not (size.endswith("@2x") and size[:-3] in directories
                                   and (template / size).is_symlink()
                                   and (template / size).readlink() == Path(size[:-3]))}
        unique = places_directories(root, directories)
    except (ConfigError, ValueError, OSError, ET.ParseError) as error:
        parser.error(str(error))
    fallback = bases.get("48x48") or next(iter(bases.values()))
    planned = {}
    reserved = set()
    try:
        text_colour = small_colour(template if opts.save_theme else opts.install or opts.base_theme)
        if opts.save_theme:
            planned, reserved = theme_folders(unique, template, template_paths, base_paths, folder_colours,
                                               ink, opts.design, marks, text_colour)
    except (ValueError, OSError, ET.ParseError) as error:
        parser.error(str(error))
    reserved.update(planned)
    for mark in marks:
        try:
            targets = destinations(unique, reserved, mark.stem, mark.source, mark.alternate)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        reserved.update(targets)
        for destination, size in targets.items():
            if size in SMALL_SIZES:
                planned[destination] = small_icon(ET.fromstring(mark.body), text_colour, mark.source, mark.label)
                continue
            base = bases.get(size) or bases.get(size.removesuffix("@2x")) or fallback
            try:
                planned[destination] = render(base, mark.body, ink, not opts.fixed, folder_colours,
                                              preserve_emblem=mark.preserve, monochrome=mark.monochrome, source=mark.source,
                                              placement=mark.placement, fit=mark.fit, label=mark.label)
            except (ValueError, TypeError, ET.ParseError) as error:
                parser.error(f"{mark.source}: {error}")
    if not planned:
        parser.error("The target has no matching Places directories")
    if not opts.check and opts.save_theme:
        try:
            save_theme(root, template, index, planned, ink, trash, opts.base_theme)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    elif not opts.check and opts.install:
        try:
            originals = {path: path.read_bytes() for path in planned if path.exists()}
            commit_changes(root, originals, {path: svg.encode() for path, svg in planned.items()}, index_change)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    elif not opts.check:
        for path, svg in planned.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                with path.open("x", encoding="utf-8") as output:
                    output.write(svg)
            else:
                tmp = path.with_suffix(".svg.new")
                with tmp.open("x", encoding="utf-8") as output:
                    output.write(svg)
                tmp.replace(path)
    print(json.dumps({"icons": len(marks), "files": len(planned), "check": opts.check,
                      "names": sorted({p.stem for p in planned})}))


if __name__ == "__main__":
    main()
