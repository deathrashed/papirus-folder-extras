"""Recognise, colour and compose folder artwork."""
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from .install_app import in_flatpak
from .installation import MARK, SIZES, managed_source, theme_index

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)
DEFAULT_THEME = Path("/run/host/share" if in_flatpak() else "/usr/share") / "icons/Papirus-Dark"
# Emblem centre and width on the 48-unit folder canvas.
DESIGNS = {
    "default": (24, 29, 18),
    "dark-paper": (24, 29, 18),
    "alternative": (33, 31, 14),
    "minimal": (24, 27, 22),
}
PAPER = {"default": "#e4e4e4", "dark-paper": "#2c2c2c"}
DEFAULT_PLACEMENT = (100, 0, 0, 0)
PLACEMENT_LIMITS = ((25, 250), (-24, 24), (-24, 24), (-180, 180))
BLUE = {
    "#007fff": "face", "#5aacff": "tab",
    "#5294e2": "face", "#4877b1": "tab",
}
PAINT = re.compile(r"(?<=:)(#[0-9a-f]{6})(?=;|$)", re.IGNORECASE)
STYLE_PAINT = re.compile(r"((?:^|[;{])\s*(fill|stroke|stop-color|filter)\s*:\s*)([^;}!]+)", re.IGNORECASE)
HEX = re.compile(r"#[0-9a-f]{6}", re.IGNORECASE)


def tag(name):
    return f"{{{SVG}}}{name}"


def box(root):
    values = root.get("viewBox")
    if values:
        x, y, w, h = map(float, values.split())
    else:
        x = y = 0
        w, h = (float(root.attrib[k].removesuffix("px")) for k in ("width", "height"))
    if x != 0 or y != 0 or w != h or w <= 0:
        raise ValueError(f"Expected a square SVG at the origin, got {(x, y, w, h)}")
    return w


def accent(base, preview_colour=None):
    face, tab = folder_shapes(base)
    colour = shape_fill(face)
    known_design = base.get("data-pfe-design") in DESIGNS or mx_art(base) is not None
    if not known_design and (BLUE.get(colour.lower()) != "face" or BLUE.get(shape_fill(tab).lower()) != "tab"):
        raise ValueError("Folder base colours were not recognized. Use --fixed for other palettes.")
    for shape in (face, tab):
        if shape is tab:
            shade = ET.fromstring(ET.tostring(shape))
            shade.attrib.pop("fill", None)
            shade.set("style", "fill:#FFFFFF;opacity:0.25" if shape_fill(tab).lower() == "#5aacff"
                      else "fill:#000000;opacity:0.16")
            parent = next(node for node in base.iter() if tab in node)
            parent.insert(list(parent).index(tab) + 1, shade)
        set_fill(shape, "currentColor")
        shape.set("class", "ColorScheme-Accent")
    sheet = ET.Element(tag("style"), {"id": "current-color-scheme", "type": "text/css"})
    sheet.text = ".ColorScheme-Accent{color:" + (preview_colour or colour) + ";}"
    base.insert(0, sheet)


def recolour_mark(mark, ink, previous=("#1d344f", "#ffffff", "#000000")):
    def new_color(old):
        return ink if old.lower() in previous else old

    for node in mark.iter():
        for paint in ("fill", "stroke", "color", "stop-color"):
            old = node.get(paint)
            if old:
                node.set(paint, new_color(old))
        if node.get("style"):
            node.set("style", PAINT.sub(lambda m: new_color(m[1]), node.attrib["style"]))


def monochrome_mark(mark, ink):
    def tint(value):
        paint = value.strip().lower()
        if paint in ("none", "transparent", "inherit") or paint.startswith("url("):
            return value
        return ink

    def tint_style(match):
        return match[1] + ("none" if match[2].lower() == "filter" else tint(match[3]))

    # Keep the gradient references so stop opacity and transparent edges survive.
    mark.attrib.setdefault("fill", ink)
    for node in mark.iter():
        node.attrib.pop("filter", None)
        if node.tag == tag("stop"):
            node.attrib.setdefault("stop-color", ink)
        for paint in ("fill", "stroke", "stop-color"):
            if paint in node.attrib:
                node.set(paint, tint(node.get(paint)))
        if node.get("style"):
            node.set("style", STYLE_PAINT.sub(tint_style, node.get("style")))
        if node.tag == tag("style") and node.text:
            node.text = STYLE_PAINT.sub(tint_style, node.text)


def small_colour(theme):
    folder = theme / "16x16/places/folder.svg"
    if folder.is_file():
        match = re.search(r"\.ColorScheme-Text\s*\{\s*color:\s*(#[0-9a-fA-F]{6})", folder.read_text())
        if match:
            return match[1]
    inherits = theme_index(theme).get("Icon Theme", "Inherits", fallback="")
    return "#dfdfdf" if "dark" in (theme.name + "," + inherits).lower() else "#444444"


def small_icon(mark, colour, source, label):
    # The standalone emblem occupies an 18-unit square on the normalised 48-unit canvas.
    root = ET.Element(tag("svg"), {"width": "16", "height": "16", "viewBox": "15 20 18 18"})
    root.append(ET.Comment(f" {MARK} "))
    if source:
        root.set("data-pfe-source", source)
    if label:
        root.set("data-pfe-name", label)
    sheet = ET.SubElement(ET.SubElement(root, tag("defs")), tag("style"),
                          {"id": "current-color-scheme", "type": "text/css"})
    sheet.text = ".ColorScheme-Text { color:" + colour + "; }"
    mark.tag = tag("g")
    for key in ("transform", "color", "viewBox", "width", "height", "data-pfe-placement", "data-pfe-fit"):
        mark.attrib.pop(key, None)
    monochrome_mark(mark, "currentColor")
    mark.set("class", "ColorScheme-Text")
    root.append(mark)
    return ET.tostring(root, encoding="unicode") + "\n"


def saved_emblem(root):
    if not len(root) or root[-1].tag != tag("g") or "color" not in root[-1].attrib:
        raise ValueError("No separate emblem found. Install the icon again from the catalogue.")
    return root[-1]


def match_ink(root, ink):
    mark = saved_emblem(root)
    recolour_mark(mark, ink, (mark.get("color").lower(),))


def saved_small_icon(root, colour):
    return small_icon(saved_emblem(root), colour, root.get("data-pfe-source"), root.get("data-pfe-name"))


def shape_fill(shape):
    return shape.get("fill", shape.get("style", "").removeprefix("fill:"))


def set_fill(shape, colour):
    if "fill" in shape.attrib:
        shape.set("fill", colour)
    else:
        shape.set("style", "fill:" + colour)


def mx_art(base):
    # MX uses two filled paths, sometimes inside a translated group.
    art = [node for node in base if node.tag != ET.Comment]
    if art and art[0].tag == tag("g"):
        art = art[0]
    if len(art) >= 2 and all(node.tag == tag("path") and HEX.fullmatch(node.get("fill", ""))
                             and "opacity" not in node.attrib for node in art[:2]):
        return art


def folder_shapes(base):
    # The Papirus tab is the opaque path. The face is the last opaque rect, above the paper.
    shapes = {}
    for shape in base:
        if (shape.tag in (tag("path"), tag("rect"))
                and HEX.fullmatch(shape.get("style", "").removeprefix("fill:"))
                and (shape.tag == tag("rect") or shape.tag not in shapes)):
            shapes[shape.tag] = shape
    if tag("path") not in shapes or tag("rect") not in shapes:
        art = mx_art(base)
        if art is not None:
            return art[1], art[0]
        raise ValueError("The base does not have a supported Papirus folder face and tab.")
    return shapes[tag("rect")], shapes[tag("path")]


def stock_emblem_colour(base_path, base_colours):
    for name in ("folder-documents.svg", "folder-development.svg", "folder-music.svg"):
        path = base_path.with_name(name)
        if not path.is_file():
            continue
        for shape in reversed(list(ET.parse(path).getroot().iter())):
            if "opacity" in shape.attrib:
                continue
            fill = shape_fill(shape).lower()
            if HEX.fullmatch(fill) and fill not in (*base_colours, *PAPER.values()):
                return fill
    return "#1d344f"


def folder_design(base):
    design = base.get("data-pfe-design")
    if design in DESIGNS:
        return design
    # Dynamic MX artwork uses currentColor on both paths instead of hex fills.
    if sum(node.tag == tag("path") and node.get("class") == "ColorScheme-Accent"
           for node in base.iter()) == 2:
        return "alternative"
    return "alternative" if mx_art(base) is not None else "default"


def change_paper(root, original, design):
    if original in PAPER and design in PAPER:
        for node in root:
            if node.tag == tag("rect") and shape_fill(node).lower() == PAPER[original]:
                set_fill(node, PAPER[design])
                root.set("data-pfe-design", design)
                return True
    return False


def design_base(svg, design):
    if not design:
        return svg
    base = ET.fromstring(svg)
    original = folder_design(base)
    if original == design:
        return svg
    if change_paper(base, original, design):
        return ET.tostring(base, encoding="unicode")
    template_name = "default" if design == "dark-paper" else design
    template = Path(__file__).with_name("assets") / (template_name + ".svg")
    frame = ET.parse(template).getroot()
    change_paper(frame, template_name, design)
    size = f"{box(base):g}"
    for dimension in ("width", "height"):
        frame.set(dimension, base.get(dimension, size))
    for shape, original_shape in zip(folder_shapes(frame), folder_shapes(base)):
        set_fill(shape, shape_fill(original_shape))
    frame.set("data-pfe-design", design)
    return ET.tostring(frame, encoding="unicode")


def emblem_transform(scale, design, placement, fit=None):
    zoom, x, y, angle = placement
    if any(type(value) is not int or not low <= value <= high
           for value, (low, high) in zip(placement, PLACEMENT_LIMITS)):
        raise ValueError("Invalid emblem placement.")
    # All emblems start on a 48px canvas, centred at (24, 29).
    cx, cy, width = DESIGNS[design]
    left, top, factor = (24, 29, 1) if fit is None else fit
    if (any(type(value) not in (int, float) for value in (left, top, factor))
            or not (-48 <= left <= 96 and -48 <= top <= 96 and 0 < factor <= 144)):
        raise ValueError("Invalid emblem fit.")
    return (f"scale({scale:g}) translate({cx + x} {cy + y}) rotate({angle}) "
            f"scale({width * zoom * factor / 1800:g}) translate({-left:g} {-top:g})")


def place_emblem(group, scale, design, placement, fit):
    group.set("transform", emblem_transform(scale, design, placement, fit))
    group.set("data-pfe-placement", json.dumps(placement))
    if fit is None:
        group.attrib.pop("data-pfe-fit", None)
    else:
        group.set("data-pfe-fit", json.dumps(fit))


def add_emblem(base, mark, ink, design, placement=DEFAULT_PLACEMENT, fit=None):
    group = ET.SubElement(base, tag("g"), {"color": ink})
    place_emblem(group, box(base) / box(mark), design, placement, fit)
    for attribute in ("fill", "stroke", "fill-rule"):
        if attribute in mark.attrib:
            group.set(attribute, mark.attrib[attribute])
    group.extend(mark)


def render(base_text, mark_text, ink, dynamic, folder_colours=None, *, preview_accent=None,
           preserve_emblem=False, monochrome=False, source=None, placement=DEFAULT_PLACEMENT, fit=None, label=""):
    base = ET.fromstring(base_text)
    design = folder_design(base)
    mark = ET.fromstring(mark_text)
    if monochrome:
        monochrome_mark(mark, ink)
    elif not preserve_emblem:
        recolour_mark(mark, ink)
    if folder_colours:
        for shape, colour in zip(folder_shapes(base), folder_colours):
            set_fill(shape, colour)
    elif dynamic:
        accent(base, preview_accent)
        base.set("data-pfe-design", design)
    add_emblem(base, mark, ink, design, placement, fit)
    if source:
        base.set("data-pfe-source", source)
    if label:
        base.set("data-pfe-name", label)
    base.insert(0, ET.Comment(f" {MARK} "))
    return ET.tostring(base, encoding="unicode") + "\n"


def recolour_stock(path, base_colours, folder_colours, base_ink, ink):
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    root = ET.fromstring(path.read_bytes(), parser)
    paints = dict(zip(base_colours, folder_colours))
    try:
        face, tab = folder_shapes(root)
    except ValueError:
        face = tab = None
    if (face is not None and root[0].tag == ET.Comment and root[0].text.strip() == MARK
            and root[-1].tag == tag("g") and "color" in root[-1].attrib):
        set_fill(face, folder_colours[0])
        set_fill(tab, folder_colours[1])
        match_ink(root, ink)
        return root
    replaced = set()
    for node in root.iter():
        if "opacity" in node.attrib:
            continue
        old = shape_fill(node).lower()
        if old in paints:
            if node is face:
                set_fill(node, folder_colours[0])
            elif node is tab:
                set_fill(node, folder_colours[1])
            else:
                set_fill(node, paints[old])
            replaced.add(old)
        elif old == base_ink and node.tag == tag("path"):
            set_fill(node, ink)
    # Papirus Desktop uses the face colour without a tab.
    desktop = path.name in ("user-desktop.svg", "folder-desktop.svg")
    if len(replaced) == len(paints) or (desktop and base_colours[0] in replaced):
        return root


def base_folders(theme):
    return {size: path for size in SIZES
            if (path := theme / size / "places" / "folder.svg").is_file()}


def theme_artwork(theme):
    paths = base_folders(theme)
    path = paths.get("48x48") or next(iter(paths.values()), None)
    if not path:
        raise ValueError("Choose an installed Papirus base theme.")
    svg = path.read_text()
    root = ET.fromstring(svg)
    colours = tuple(shape_fill(shape) for shape in folder_shapes(root))
    ink = stock_emblem_colour(path, tuple(c.lower() for c in colours))
    metadata = theme / ".papirus-folder-extras.json"
    if metadata.is_file():
        saved = json.loads(metadata.read_text()).get("ink", "")
        if HEX.fullmatch(saved):
            ink = saved
    return svg, folder_design(root), colours, ink


def stock_folders(base_path, folder_colours, ink, design=None):
    base = ET.parse(base_path).getroot()
    base_colours = tuple(shape_fill(shape).lower() for shape in folder_shapes(base))
    base_ink = stock_emblem_colour(base_path, base_colours)
    colours = folder_colours or base_colours
    original = folder_design(base)
    new_frame = None
    if design and design != original:
        new_frame = design_base(base_path.read_text(), design)
    # Keep explicitly named colour families intact, including their own aliases.
    places = base_path.parent
    families = {p.stem.removeprefix("folder-").removesuffix("-documents")
                for p in places.glob("folder-*-documents.svg") if managed_source(p) is None
                and p.with_name(p.stem.removesuffix("-documents") + ".svg").is_file()}
    prefixes = tuple(f"{kind}-{colour}-" for colour in families for kind in ("folder", "user"))
    for path in places.iterdir():
        if path.suffix != ".svg" or not path.name.startswith(("folder", "user-")):
            continue
        if path.name.startswith(prefixes) or path.stem.removeprefix("folder-") in families or not path.is_file():
            continue
        root = recolour_stock(path, base_colours, colours, base_ink, ink)
        if root is None:
            continue
        if new_frame and change_paper(root, original, design):
            yield path.name, ET.tostring(root, encoding="unicode") + "\n"
            continue
        # Only separate stock emblems when the folder is the standard Papirus prefix.
        if new_frame and (path == base_path or (
                original in PAPER and len(root) >= len(base)
                and all(a.tag == b.tag and a.get("d") == b.get("d") for a, b in zip(base, root)))):
            frame = ET.fromstring(new_frame)
            for shape, colour in zip(folder_shapes(frame), colours):
                set_fill(shape, colour)
            if len(root) > len(base):
                mark = ET.Element(tag("svg"), {"viewBox": "0 0 48 48"})
                group = ET.SubElement(mark, tag("g"), {"transform": f"scale({48 / box(root):g})"})
                group.extend(root[len(base):])
                add_emblem(frame, mark, ink, design)
            root = frame
        yield path.name, ET.tostring(root, encoding="unicode") + "\n"
