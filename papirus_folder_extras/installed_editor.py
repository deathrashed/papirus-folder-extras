"""Edit the embedded emblem without requiring its original catalogue."""
import json
import re
from xml.etree import ElementTree as ET

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from . import artwork, installation
from .placement import Placement


def saved_placement(root):
    if not len(root) or root[-1].tag != artwork.tag("g") or "color" not in root[-1].attrib:
        raise ValueError("This icon has no separate editable emblem.")
    group = root[-1]
    design = artwork.folder_design(root)
    fit = json.loads(group.get("data-pfe-fit", "null"))
    if "data-pfe-placement" in group.attrib:
        values = json.loads(group.get("data-pfe-placement"))
    else:
        # Earlier releases only stored the computed SVG transform.
        transform = group.get("transform", "")
        match = re.fullmatch(r"scale\([\d.]+\) translate\((-?\d+) (-?\d+)\) rotate\((-?\d+)\) "
                             r"scale\(([\d.]+)\) translate\(-24 -29\)", transform)
        if match:
            cx, cy, width = artwork.DESIGNS[design]
            values = (round(float(match[4]) * 1800 / width), int(match[1]) - cx, int(match[2]) - cy, int(match[3]))
        elif re.fullmatch(r"scale\([\d.]+\)", transform):
            values = artwork.DEFAULT_PLACEMENT
        else:
            raise ValueError("Unrecognised emblem placement. The original icon was left unchanged.")
    artwork.emblem_transform(1, design, values, fit)
    return values, fit


def folder_paints(root):
    accent = [node for node in root.iter() if node.get("class") == "ColorScheme-Accent" or "data-pfe-fixed" in node.attrib]
    if len(accent) == 2:
        return accent[1], accent[0]
    return artwork.folder_shapes(root)


class InstalledEditor(QDialog):
    def __init__(self, parent, path, label, theme, duplicate):
        super().__init__(parent)
        self.setWindowTitle("Duplicate Icon" if duplicate else "Edit Icon")
        self.setMinimumWidth(456)
        self.original = path.read_bytes()
        root = ET.fromstring(self.original)
        values, self.fit = saved_placement(root)
        group = root[-1]
        group.attrib.pop("transform", None)
        mark = ET.Element(artwork.tag("svg"), {"viewBox": "0 0 48 48"})
        mark.append(group)
        self.mark = ET.tostring(mark, encoding="unicode")
        self.original_colours = [artwork.shape_fill(node) for node in folder_paints(root)] + [group.get("color")]
        try:
            _, _, colours, ink = artwork.theme_artwork(theme)
            self.defaults = [*colours, ink]
        except (ValueError, OSError, ET.ParseError):
            self.defaults = self.original_colours

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        if duplicate:
            self.name = QLineEdit(label[:67] + " Copy")
            self.name.setMaxLength(72)
            self.name.setAccessibleName("Copy Name")
            layout.addWidget(self.name)
            self.name.selectAll()
            self.name.textChanged.connect(self.refresh)
        self.preview = QSvgWidget()
        self.preview.setFixedSize(196, 196)
        self.preview.setAccessibleName("Folder Preview")
        layout.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignHCenter)
        self.placement = Placement()
        self.placement.set_values(values)
        self.placement.changed.connect(self.refresh)
        self.placement.fit_requested.connect(self.fit_emblem)
        header = QHBoxLayout()
        title = QLabel("Placement")
        title.setProperty("role", "heading")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.placement.fit_button)
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset)
        header.addWidget(reset)
        layout.addLayout(header)
        layout.addWidget(self.placement)
        self.colour_fields = []
        self.pickers = []
        colours = QGridLayout()
        for index, (title, value) in enumerate(zip(("Face", "Tab", "Emblem"), self.original_colours)):
            field = QLineEdit(value)
            field.setAccessibleName(title + " Colour")
            field.setMinimumWidth(66)
            field.textChanged.connect(self.refresh)
            picker = QPushButton()
            picker.setAccessibleName("Pick " + title + " Colour")
            picker.setFixedWidth(29)
            picker.clicked.connect(lambda checked=False, f=field: self.pick(f))
            self.colour_fields.append(field)
            self.pickers.append(picker)
            colours.addWidget(QLabel(title), 0, index * 2, 1, 2)
            colours.addWidget(field, 1, index * 2)
            colours.addWidget(picker, 1, index * 2 + 1)
        layout.addLayout(colours)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.restore = buttons.addButton("Restore Defaults", QDialogButtonBox.ButtonRole.ResetRole)
        self.restore.setToolTip("Reset placement and use the selected theme’s colours.")
        self.restore.clicked.connect(self.restore_defaults)
        self.save = buttons.button(QDialogButtonBox.StandardButton.Save)
        self.save.setObjectName("primaryAction")
        if duplicate:
            self.save.setText("Duplicate")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.duplicate = duplicate
        self.refresh()

    def pick(self, field):
        colour = QColorDialog.getColor(QColor(field.text()), self, field.accessibleName())
        if colour.isValid():
            field.setText(colour.name())

    def reset(self):
        self.fit = None
        self.placement.set_values(artwork.DEFAULT_PLACEMENT)
        self.refresh()

    def restore_defaults(self):
        for field, value in zip(self.colour_fields, self.defaults):
            field.setText(value)
        self.reset()

    def fit_emblem(self, mode):
        try:
            self.fit = self.placement.fit(self.mark, mode, self.fit)
        except ValueError as error:
            self.error.setText(str(error))
            self.error.show()
            return
        self.refresh()

    def apply(self, root):
        saved_placement(root)
        group = root[-1]
        shapes = folder_paints(root)
        artwork.place_emblem(group, artwork.box(root) / 48, artwork.folder_design(root),
                             self.placement.values(), self.fit)
        for index, field in enumerate(self.colour_fields):
            value = field.text().strip()
            if value.lower() == self.original_colours[index].lower():
                continue
            if not artwork.HEX.fullmatch(value):
                raise ValueError("Enter colours as #RRGGBB.")
            if index == 2:
                artwork.monochrome_mark(group, value)
                group.set("color", value)
            else:
                shape = shapes[index]
                if shape.get("class") == "ColorScheme-Accent":
                    del shape.attrib["class"]
                    shape.set("data-pfe-fixed", "true")
                    if index == 1:
                        # The accent tab has a second translucent copy for shading.
                        parent = next(node for node in root.iter() if shape in node)
                        pos = list(parent).index(shape) + 1
                        if pos < len(parent) and "opacity:" in parent[pos].get("style", ""):
                            del parent[pos]
                artwork.set_fill(shape, value)

    def refresh(self):
        for field, picker in zip(self.colour_fields, self.pickers):
            swatch = QPixmap(15, 13)
            colour = QColor(field.text())
            swatch.fill(colour if colour.isValid() else Qt.GlobalColor.transparent)
            picker.setIcon(QIcon(swatch))
        try:
            if self.duplicate:
                installation.custom_stem(self.name.text().strip())
            root = ET.fromstring(self.original)
            self.apply(root)
            self.preview.load(ET.tostring(root))
        except (ValueError, TypeError, ET.ParseError) as error:
            self.error.setText(str(error))
            self.error.show()
            self.save.setEnabled(False)
        else:
            self.error.hide()
            self.save.setEnabled(True)
