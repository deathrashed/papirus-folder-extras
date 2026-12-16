"""Measure visible SVG artwork and edit its placement in a folder."""
from PySide6.QtCore import QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QBitmap, QImage, QPainter, QRegion, QTransform
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QGridLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QSpinBox,
    QWidget,
)

from . import artwork


def visible_fit(mark, angle, mode, previous=None):
    # Measure at 8 pixels per SVG unit, with room for rotation around (24, 29).
    image = QImage(768, 768, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        painter.translate(384, 384)
        painter.rotate(angle)
        painter.scale(8, 8)
        QSvgRenderer(mark.encode()).render(painter, QRectF(-24, -29, 48, 48))
    # createAlphaMask discards semi-transparent artwork below 50% opacity.
    bounds = QRegion(QBitmap.fromImage(image.createMaskFromColor(0))).boundingRect()
    if bounds.isEmpty():
        raise ValueError("The emblem has no visible artwork to fit.")
    centre = QRectF(bounds).center()
    x, y = QTransform().rotate(-angle).map((centre.x() - 384) / 8, (centre.y() - 384) / 8)
    width, height = bounds.width(), bounds.height()
    if mode == "Auto Centre":
        factor = previous[2] if previous else 1
    else:
        extent = {"Fit to Width": width, "Fit to Height": height, "Fit to Area": max(width, height)}
        factor = 18 * 8 / extent[mode]
    return (24 + x, 29 + y, factor)


class Placement(QWidget):
    changed = Signal()
    fit_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.fit_button = QPushButton("Fit")
        self.fit_button.setAccessibleName("Fit Emblem")
        menu = QMenu(self.fit_button)
        for mode in ("Auto Centre", "Fit to Width", "Fit to Height", "Fit to Area"):
            menu.addAction(mode)
        menu.triggered.connect(lambda action: self.fit_requested.emit(action.text()))
        self.fit_button.setMenu(menu)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.setColumnMinimumWidth(3, 8)
        self.placement_fields = []
        self.placement_sliders = []
        for i, (label, suffix, row, col) in enumerate((
            ("Zoom", "%", 0, 0), ("X", "", 1, 0), ("Y", "", 1, 4), ("Rotate", "°", 0, 4),
        )):
            field = QSpinBox()
            field.setRange(*artwork.PLACEMENT_LIMITS[i])
            field.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            field.setFixedWidth(60)
            field.setAlignment(Qt.AlignmentFlag.AlignCenter)
            field.setSuffix(suffix)
            field.setAccessibleName(label)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setAccessibleName(label)
            if label in ("X", "Y"):
                direction = "right" if label == "X" else "down"
                tip = f"Positive values move the emblem {direction} on a 48 × 48 grid."
                field.setToolTip(tip)
                slider.setToolTip(tip)
            slider.setRange(field.minimum(), field.maximum())
            slider.valueChanged.connect(field.setValue)
            field.valueChanged.connect(slider.setValue)
            field.setValue(artwork.DEFAULT_PLACEMENT[i])
            field.valueChanged.connect(self.changed)
            self.placement_fields.append(field)
            self.placement_sliders.append(slider)
            title = QLabel(label)
            title.setBuddy(field)
            grid.addWidget(title, row, col)
            grid.addWidget(slider, row, col + 1)
            grid.addWidget(field, row, col + 2)
            grid.setColumnStretch(col + 1, 1)
        self.zoom, self.offset_x, self.offset_y, self.rotation = self.placement_fields

    def values(self):
        return tuple(field.value() for field in self.placement_fields)

    def fit(self, mark, mode, previous):
        zoom, _, _, angle = self.values()
        fit = visible_fit(mark, angle, mode, previous)
        self.set_values((zoom if mode == "Auto Centre" else 100, 0, 0, angle))
        return fit

    def set_values(self, placement):
        for field, slider, value in zip(self.placement_fields, self.placement_sliders, placement):
            with QSignalBlocker(field):
                field.setValue(value)
                slider.setValue(value)
