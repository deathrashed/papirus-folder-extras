"""Derive the workspace style from Qt and KDE's current colour roles."""
from string import Template

from PySide6.QtGui import QColor, QPalette

from .install_app import APP_ICON

ASSETS = APP_ICON.parent
STYLE = Template((ASSETS / "workspace.qss").read_text(encoding="utf-8"))


def kde_colour(value):
    if isinstance(value, str):
        value = value.split(",")
    if isinstance(value, list) and len(value) == 3:
        try:
            colour = QColor(*(int(component) for component in value))
            if colour.isValid():
                return colour
        except ValueError:
            pass
    return QColor()


def mix(base, other, weight):
    return QColor.fromRgbF(
        *(left * (1 - weight) + right * weight for left, right in zip(base.getRgbF()[:3], other.getRgbF()[:3]))
    )


def workspace_style(palette, config):
    def colour(key, role):
        preferred = kde_colour(config.value(key))
        return preferred if preferred.isValid() else palette.color(role)

    role = QPalette.ColorRole
    window = colour("Colors:Window/BackgroundNormal", role.Window)
    text = colour("Colors:Window/ForegroundNormal", role.WindowText)
    view = colour("Colors:View/BackgroundNormal", role.Base)
    control = colour("Colors:Button/BackgroundNormal", role.Button)
    accent = colour("Colors:Selection/BackgroundNormal", role.Highlight)
    on_accent = colour("Colors:Selection/ForegroundNormal", role.HighlightedText)
    values = {
        "window": window,
        "text": text,
        "muted": mix(window, text, 0.70),
        "panel": mix(window, view, 0.55),
        "input": mix(window, view, 0.70),
        "control": control,
        "border": mix(window, text, 0.20),
        "checkbox": mix(window, text, 0.55),
        "hover": mix(control, accent, 0.19),
        "pressed": mix(window, accent, 0.20),
        "disabled": mix(window, control, 0.45),
        "selected": accent,
        "on_selected": on_accent,
        "accent_hover": mix(accent, on_accent, 0.13),
        "accent_pressed": mix(accent, window, 0.18),
        "accent_disabled": mix(window, accent, 0.18),
        "focus": accent,
    }
    return STYLE.substitute({key: value.name() for key, value in values.items()}, assets=ASSETS.as_posix())
