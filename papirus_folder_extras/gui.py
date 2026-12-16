"""Browse, recolour, and generate Papirus folder icons with Qt Widgets."""
import json
import os
import re
import sys
from configparser import Error as ConfigError
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from PySide6.QtCore import (
    QEvent,
    QFileSystemWatcher,
    QProcess,
    QSettings,
    QSignalBlocker,
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import artwork, generate, installation, theme
from .appearance import kde_colour, workspace_style
from .catalogue_search import (
    ALL,
    COLLECTIONS,
    DASHBOARD,
    ICONIFY,
    KINDS,
    LOBE,
    LUCIDE,
    MDI,
    MY_SVGS,
    ONLINE,
    SIMPLE,
    THESVG,
    CatalogueSearch,
)
from .folder_icon import set_folder_icon
from .iconify_online import IconifyClient
from .install_app import (
    APP_ICON,
    APP_ID,
    APP_NAME,
    FLATPAK_ID,
    data_home,
    icon_home,
    in_flatpak,
)
from .installed_editor import InstalledEditor
from .placement import Placement
from .tools_ui import Tools

ICONIFY_API = "https://api.iconify.design"
THEME = "Theme colours"
ACCENT = "KDE accent"
CUSTOM = "Custom"
PRESETS = {
    "Papirus Blue": ("#5294e2", "#4877b1", "#1d344f"),
    "Fedora Blue": ("#007fff", "#5aacff", "#ffffff"),
    "Forest Green": ("#41785b", "#2b5742", "#ffffff"),
}
CHECKED = Qt.CheckState.Checked
SLUG = Qt.ItemDataRole.UserRole
DISPLAY_NAME = SLUG + 1
TILE_HEIGHT = 94
DESIGN_SETTINGS = {"default": "Papirus", "alternative": "MX alternative"}


@lru_cache(maxsize=1)
def coloured_emblem(mark):
    # Sample the untinted artwork once while editing, including CSS and gradients.
    image = QImage(96, 96, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        QSvgRenderer(mark.encode()).render(painter)
    return not image.allGray()


def button(label, action):
    widget = QPushButton(label)
    widget.clicked.connect(action)
    return widget


def heading(text):
    label = QLabel(text)
    label.setProperty("role", "heading")
    return label


def caption(text, widget):
    label = QLabel(text)
    label.setBuddy(widget)
    return label


def divider():
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


def panel_layout(widget):
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(10, 10, 10, 10)
    layout.setSpacing(8)
    return layout


def list_footer(count, actions=(), more=None):
    layout = QGridLayout()
    layout.setVerticalSpacing(4)
    layout.setHorizontalSpacing(8)
    layout.addWidget(divider(), 0, 0, 1, -1)
    layout.addWidget(count, 1, 0, 1, 2 if more is not None else 1)
    if more is not None:
        layout.addWidget(more, 1, 2)
    for column, action in enumerate(actions):
        layout.setColumnStretch(column, 1)
        layout.addWidget(action, 2, column)
    return layout


def themes(roots):
    found = {}
    for root in roots:
        for path in sorted(root.glob("*/index.theme")):
            if path.is_file() and path.parent.resolve().is_relative_to(root.resolve()):
                found.setdefault(path.parent.name, path.parent.resolve())
    return found


class FolderLabels(QStyledItemDelegate):
    def displayText(self, value, locale):
        slug = value.removeprefix("folder-").removeprefix("extra-")
        return slug.replace("-", " ").replace("_", " ").title()

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.text = index.data(DISPLAY_NAME) or option.text


class CatalogueTiles(QStyledItemDelegate):
    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def sizeHint(self, option, index):
        # Layout must never render SVGs or fetch online icons for offscreen rows.
        return QSize(122, TILE_HEIGHT)

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        key = index.data(SLUG)
        if key not in self.window.results.matches:
            return
        option.text = self.window.folder_names.get(self.window.results.identity(key), self.window.results.matches[key])
        option.features |= QStyleOptionViewItem.ViewItemFeature.HasDecoration
        option.icon = self.window.tile_icon(key)

    def editorEvent(self, event, model, option, index):
        # Clicks toggle the whole tile, including the checkbox.
        return event.type() == QEvent.Type.KeyPress and super().editorEvent(event, model, option, index)


class FolderGrid(QListView):
    def __init__(self, listing, title):
        super().__init__()
        self.setObjectName("folderGrid")
        self.setAccessibleName(title)
        self.setModel(listing.model())
        self.setSelectionModel(listing.selectionModel())
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setIconSize(QSize(64, 64))
        self.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width, height = self.viewport().size().toTuple()
        columns = max(1, width // 126)
        rows = max(1, height // TILE_HEIGHT)
        self.setGridSize(QSize(width // columns, max(TILE_HEIGHT, height // rows)))


class FolderExtras(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.setObjectName("workspace")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(APP_ICON)))
        self.resize(980, 680)

        data = data_home()
        self.user_roots = (icon_home(), Path.home() / ".icons")
        cache = data / "papirus-folder-extras"
        self.catalogues = {
            SIMPLE: Path(settings.value("catalogue", str(cache / "simple-icons" / "icons"))),
            DASHBOARD: Path(settings.value("dashboard", str(cache / "dashboard-icons" / "svg"))),
            LOBE: Path(settings.value("lobe", str(cache / "lobe-icons"))),
            THESVG: Path(settings.value("thesvg", str(cache / "thesvg"))),
            LUCIDE: cache / "iconify" / "lucide" / "icons.json",
            MDI: cache / "iconify" / "mdi" / "icons.json",
            ICONIFY: Path(settings.value("iconify", str(cache / "iconify" / "icons.json"))),
            MY_SVGS: cache / "custom-svg",
        }
        config_root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        self.kdeglobals = str(config_root / "kdeglobals")
        self.theme_watch = QFileSystemWatcher(self)
        if config_root.is_dir():
            self.theme_watch.addPath(str(config_root))
        self.theme_watch.directoryChanged.connect(self.desktop_changed)
        self.theme_watch.fileChanged.connect(self.desktop_changed)
        self.theme_poll = QTimer(self)
        self.theme_poll.setInterval(750)
        self.theme_poll.timeout.connect(self.check_theme_file)
        self.custom = settings.value("custom", list(PRESETS["Papirus Blue"]))
        self.results = CatalogueSearch(self.catalogues)
        self.iconify = IconifyClient(ICONIFY_API, cache / "iconify" / "downloads", self)
        self.iconify.search_finished.connect(self.show_search_results)
        self.iconify.icon_finished.connect(self.icon_downloaded)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(275)
        self.search_timer.timeout.connect(self.search_iconify)
        self.search_token = 0
        self.download_job = None
        self.download_pending = set()

        self.source = QComboBox()
        self.source.setAccessibleName("Icon catalogue")
        self.source.addItems([ALL, SIMPLE, DASHBOARD, LOBE, THESVG, ONLINE, *COLLECTIONS, MY_SVGS])
        self.source.setCurrentText(settings.value("source", SIMPLE if self.catalogues[SIMPLE].is_dir() else ALL))
        self.browse = button("Open…", self.open_catalogue)
        self.browse.setAccessibleName("Open catalogue")
        self.import_button = button("Import SVG…", self.import_svg)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search icons")
        self.search.setPlaceholderText("Search by name or slug")
        self.search.setClearButtonEnabled(True)
        self.variant = QComboBox()
        self.variant.setAccessibleName("Emblem variant")
        self.variant.setToolTip("Dark and Light match named variants. Color also finds coloured SVG artwork.")
        self.variant.addItems(["All variants", "Dark", "Light", "Color"])
        self.icons = QListWidget()
        self.icons.setObjectName("catalogueList")
        self.icons.setAccessibleName("Folder emblems")
        self.icons.setUniformItemSizes(True)
        self.icons.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.count = QLabel()
        self.count.setProperty("role", "muted")
        self.select_all = button("Select All", lambda: self.check_catalogue(CHECKED))
        self.clear = button("Clear", lambda: self.check_catalogue(Qt.CheckState.Unchecked))
        self.clear.setToolTip("Clear selection")
        self.more_results = button("More Results", self.search_more)
        self.more_results.hide()

        self.base_theme = QComboBox()
        self.base_theme.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.base_theme.setMinimumContentsLength(4)
        self.design = QComboBox()
        self.design.setAccessibleName("Folder design")
        for design in artwork.DESIGNS:
            self.design.addItem(design.replace("-", " ").title(), design)
        self.scan_themes(settings.value("base_override", ""))
        self.preset = QComboBox()
        self.preset.addItems([THEME, ACCENT, *PRESETS, CUSTOM])
        self.preset.setCurrentText(settings.value("palette_mode", CUSTOM if settings.value("preset") == CUSTOM else THEME))
        self.colour_fields = []
        self.colour_controls = [heading("Folder Colours")]
        self.theme_grid = QGridLayout()
        self.theme_grid.setHorizontalSpacing(8)
        self.theme_grid.setVerticalSpacing(4)
        choices = (("&Base Theme", self.base_theme), ("&Design", self.design), ("&Palette", self.preset))
        for column, (label, combo) in enumerate(choices):
            title = caption(label, combo)
            self.colour_controls.extend((title, combo))
            self.theme_grid.addWidget(title, 1, column)
            self.theme_grid.addWidget(combo, 2, column)
        for column, name in enumerate(("Face", "Tab", "Emblem")):
            field = QLineEdit()
            field.setPlaceholderText("#RRGGBB")
            field.setProperty("colourField", True)
            field.setMaxLength(7)
            field.setMinimumWidth(66)
            field.setAccessibleName(name + " colour")
            field.textEdited.connect(self.colour_edited)
            picker = button("", lambda checked=False, f=field: self.pick_colour(f))
            picker.setAccessibleName("Pick " + name.lower() + " colour")
            picker.setToolTip(picker.accessibleName())
            picker.setIconSize(QSize(15, 13))
            picker.setFixedWidth(29)
            row = QHBoxLayout()
            row.setSpacing(4)
            row.addWidget(field, 1)
            row.addWidget(picker)
            title = caption(name, field)
            self.colour_controls.extend((title, field, picker))
            self.theme_grid.addWidget(title, 3, column)
            self.theme_grid.addLayout(row, 4, column)
            self.theme_grid.setColumnStretch(column, 1)
            self.colour_fields.append((field, picker))

        self.preview = QSvgWidget()
        self.preview.setAccessibleName("Folder icon preview")
        self.preview.setMinimumSize(148, 148)
        self.preview.setMaximumSize(270, 270)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.preview_name = QLabel()
        self.preview_name.setObjectName("previewName")
        self.preview_name.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.preview_name.setWordWrap(True)
        self.preview_name.setTextFormat(Qt.TextFormat.PlainText)
        self.folder_names = {}
        self.folder_name = QLineEdit()
        self.folder_name.setObjectName("folderName")
        self.folder_name.setAccessibleName("Folder Name")
        self.folder_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.folder_name.setMaxLength(72)
        self.folder_name.setToolTip("Edit the installed icon name. Clear to restore the original name.")
        self.folder_name.textEdited.connect(self.rename_folder)
        self.folder_name.editingFinished.connect(self.finish_name)
        preview_box = QWidget()
        preview_layout = QVBoxLayout(preview_box)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(5)
        preview_stage = QHBoxLayout()
        preview_stage.addStretch(1)
        preview_stage.addWidget(self.preview, 3)
        preview_stage.addStretch(1)
        preview_layout.addStretch()
        preview_layout.addLayout(preview_stage, 100)
        preview_layout.addWidget(self.preview_name)
        preview_layout.addWidget(self.folder_name)
        preview_layout.addStretch()

        self.target_theme = QComboBox()
        self.target_theme.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.target_theme.setMinimumContentsLength(15)
        self.install_button = button("Add Icons", self.install)
        self.install_button.setObjectName("primaryAction")
        self.save_theme_button = button("Save as New Theme…", self.save_theme)
        self.theme_grid.addWidget(self.colour_controls[0], 0, 0, 1, 2)
        self.theme_grid.addWidget(self.save_theme_button, 0, 2)
        self.target_label = heading("&Install Target")
        self.target_label.setBuddy(self.target_theme)
        self.theme_grid.addWidget(divider(), 5, 0, 1, 3)
        self.theme_grid.addWidget(self.target_label, 6, 0, 1, 3)
        self.theme_grid.addWidget(self.target_theme, 7, 0, 1, 2)
        self.theme_grid.addWidget(self.install_button, 7, 2)
        self.match_ink = button("Match Emblem Colour", lambda: self.manage_icons("ink"))
        self.match_ink.setToolTip("Apply this theme’s emblem colour to the selected icons without moving them.")
        self.theme_grid.addWidget(self.match_ink, 7, 2)
        self.match_ink.hide()
        self.status = QLabel()
        self.status.setProperty("role", "muted")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.process = QProcess(self)
        self.process.finished.connect(self.generated)
        self.process.errorOccurred.connect(self.process_error)
        self.busy = False

        catalogue_header = QGridLayout()
        catalogue_header.setSpacing(8)
        catalogue_header.setColumnStretch(0, 1)
        catalogue_header.addWidget(self.source, 0, 0)
        catalogue_header.addWidget(self.browse, 0, 1)
        catalogue_header.addWidget(self.search, 1, 0)
        catalogue_header.addWidget(self.variant, 1, 1)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)
        self.tabs = QTabBar()
        self.tabs.setAccessibleName("Icon views")
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(False)
        self.tabs.addTab("Catalogue")
        self.tabs.addTab("Installed")
        self.tabs.setObjectName("mainTabs")
        for name in ("System", "Tray", "Themes"):
            self.tabs.addTab(name)
        if in_flatpak():
            self.tabs.setTabEnabled(3, False)
            self.tabs.setTabToolTip(3, "Use the AppImage or Linux archive for Plasma tray integration.")
        left_layout.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignLeft)
        pages = QStackedWidget()
        pages.setObjectName("workspacePanel")
        pages.setMinimumWidth(300)
        left_layout.addWidget(pages, 1)
        catalogue_page = QWidget()
        pages.addWidget(catalogue_page)
        catalogue = panel_layout(catalogue_page)
        catalogue.addLayout(catalogue_header)
        catalogue.addWidget(self.icons, 1)
        actions = (self.select_all, self.clear, self.import_button)
        catalogue.addLayout(list_footer(self.count, actions, self.more_results))

        saved_page = QWidget()
        pages.addWidget(saved_page)
        saved = panel_layout(saved_page)
        self.installed_search = QLineEdit()
        self.installed_search.setAccessibleName("Search installed icons")
        self.installed_search.setPlaceholderText("Search installed icons")
        self.installed_search.setClearButtonEnabled(True)
        self.installed = QListWidget()
        self.installed.setObjectName("catalogueList")
        self.installed.setAccessibleName("Installed folder icons")
        self.installed.setIconSize(QSize(34, 34))
        self.installed.setSelectionMode(QListView.SelectionMode.ExtendedSelection)
        self.installed_count = QLabel()
        self.installed_count.setProperty("role", "muted")
        self.installed_count.setTextFormat(Qt.TextFormat.PlainText)
        self.applied_timer = QTimer(self)
        self.applied_timer.setSingleShot(True)
        self.applied_timer.timeout.connect(lambda: self.installed_count.setText(self.installed_summary))
        self.add_small = button("Add 16×16", lambda: self.manage_icons("small"))
        self.add_small.setToolTip("Create missing 16×16 emblems for the selected icons.")
        search_row = QHBoxLayout()
        search_row.addWidget(self.installed_search, 1)
        search_row.addWidget(self.add_small)
        saved.addLayout(search_row)
        saved.addWidget(self.installed, 1)
        self.edit_icon = button("Edit", lambda: self.manage_icons("edit"))
        self.rename_icon = button("Rename", lambda: self.manage_icons("rename"))
        self.duplicate_icon = button("Duplicate", lambda: self.manage_icons("duplicate"))
        self.remove_icons = button("Remove", lambda: self.manage_icons("remove"))
        manage = QHBoxLayout()
        manage.setSpacing(6)
        for action in (self.edit_icon, self.rename_icon, self.duplicate_icon, self.remove_icons):
            manage.addWidget(action, 1)
        saved.addLayout(manage)
        self.apply_folder = button("Apply to Folder…", self.choose_folder)
        self.apply_folder.setObjectName("primaryAction")
        self.apply_folder.setToolTip("Choose a folder, or drop one from your file manager onto an installed icon.")
        saved.addLayout(list_footer(self.installed_count, more=self.apply_folder))
        self.installed.itemSelectionChanged.connect(self.update_management)
        self.left_pages = pages
        self.tabs.currentChanged.connect(self.change_view)
        self.installed_search.textChanged.connect(self.filter_installed)
        self.installed.currentItemChanged.connect(self.refresh_preview)

        right = QWidget()
        controls = QVBoxLayout(right)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(8)
        preview_caption = heading("Folder Preview")
        preview_header = QHBoxLayout()
        self.preview_caption = preview_caption
        preview_header.addWidget(preview_caption)
        preview_header.addStretch()
        self.catalogue_mode, self.preview_mode = QTabBar(), QTabBar()
        for mode, title in ((self.catalogue_mode, "Catalogue"), (self.preview_mode, "Installed")):
            mode.setAccessibleName(title + " preview mode")
            mode.setDrawBase(False)
            mode.addTab("Grid")
            mode.addTab("Single")
            preview_header.addWidget(mode)
        self.catalogue_mode.setCurrentIndex(1)
        self.preview_mode.hide()
        controls.addLayout(preview_header)
        panel = QFrame()
        panel.setObjectName("workspacePanel")
        controls.addWidget(panel, 1)
        body = panel_layout(panel)
        self.installed_grid = FolderGrid(self.installed, "Installed icon grid")
        self.installed_grid.setSelectionMode(QListView.SelectionMode.ExtendedSelection)
        self.installed_grid.setItemDelegate(FolderLabels(self.installed_grid))
        for target in (self.installed.viewport(), self.installed_grid.viewport(), self.preview):
            target.setAcceptDrops(True)
            target.installEventFilter(self)
        self.catalogue_grid = FolderGrid(self.icons, "Available folder icons")
        self.catalogue_grid.setUniformItemSizes(True)
        self.catalogue_grid.setItemDelegate(CatalogueTiles(self))
        self.catalogue_grid.clicked.connect(self.toggle_tile)
        self.catalogue_grid.doubleClicked.connect(lambda index: self.catalogue_mode.setCurrentIndex(1))
        self.thumbnail = lru_cache(maxsize=96)(self.render_thumbnail)
        self.failed_tiles = set()
        self.available = set()
        self.saved_icons = {}
        self.preview_pages = QStackedWidget()
        self.preview_pages.addWidget(preview_box)
        self.preview_pages.addWidget(self.installed_grid)
        self.preview_pages.addWidget(self.catalogue_grid)
        body.addWidget(self.preview_pages, 1)
        self.preview_mode.currentChanged.connect(self.refresh_preview)
        self.catalogue_mode.currentChanged.connect(self.change_catalogue_mode)
        for view in (self.installed, self.installed_grid):
            view.activated.connect(lambda index: self.preview_mode.setCurrentIndex(1))
        self.placements = {}
        self.mono_emblems = set()
        self.monochrome = QCheckBox("Monochrome")
        self.monochrome.setToolTip("Use the Emblem colour for this icon.")
        self.monochrome.clicked.connect(self.toggle_monochrome)
        self.adjust = QToolButton()
        self.adjust.setText("Placement")
        self.adjust.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.adjust.setCheckable(True)
        self.adjust.setArrowType(Qt.ArrowType.RightArrow)
        self.reset_placement = button("Reset", self.reset_emblem)
        self.reset_placement.setAccessibleName("Reset emblem placement")
        self.reset_placement.hide()
        self.fits = {}
        self.adjustments = Placement()
        self.adjustments.changed.connect(self.adjust_emblem)
        self.adjustments.fit_requested.connect(self.fit_emblem)
        self.zoom, self.offset_x, self.offset_y, self.rotation = self.adjustments.placement_fields
        self.fit_button = self.adjustments.fit_button
        self.fit_button.hide()
        self.adjustments.hide()
        self.adjust.toggled.connect(self.toggle_adjustments)
        self.editor = QWidget()
        editor = QVBoxLayout(self.editor)
        editor.setContentsMargins(0, 0, 0, 0)
        adjustment_header = QHBoxLayout()
        adjustment_header.addWidget(self.adjust)
        adjustment_header.addStretch()
        adjustment_header.addWidget(self.monochrome)
        adjustment_header.addWidget(self.fit_button)
        adjustment_header.addWidget(self.reset_placement)
        editor.addLayout(adjustment_header)
        editor.addWidget(self.adjustments)
        body.addWidget(self.editor)
        colour_divider = divider()
        self.colour_controls.append(colour_divider)
        body.addWidget(colour_divider)
        body.addLayout(self.theme_grid)
        self.folder_panel = panel
        self.tools = Tools(self)
        pages.addWidget(self.tools.left)
        controls.addWidget(self.tools.right, 1)
        self.tools.right.hide()
        self.splitter = QSplitter()
        self.splitter.setObjectName("workspaceSplit")
        self.splitter.setHandleWidth(14)
        self.splitter.addWidget(left)
        self.splitter.addWidget(right)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([367, 613])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        layout.addWidget(self.splitter, 1)
        layout.addWidget(self.status)

        self.variant.currentIndexChanged.connect(self.filter_icons)
        self.search.textChanged.connect(self.filter_icons)
        self.source.currentTextChanged.connect(self.load_catalogue)
        self.icons.currentItemChanged.connect(self.refresh_preview)
        self.icons.itemChanged.connect(self.selection_changed)
        self.base_theme.currentIndexChanged.connect(self.load_base)
        self.design.currentIndexChanged.connect(self.load_base)
        self.target_theme.currentIndexChanged.connect(self.update_actions)
        self.target_theme.currentIndexChanged.connect(self.load_installed)
        self.preset.currentTextChanged.connect(self.apply_preset)
        QApplication.instance().paletteChanged.connect(self.sync_appearance)
        self.addAction("Find", QKeySequence.StandardKey.Find,
                       lambda: (self.tools.search if self.tabs.currentIndex() >= 2 else
                                self.installed_search if self.tabs.currentIndex() else self.search).setFocus())
        self.desktop_changed()
        saved = settings.value("design")
        saved_design = self.design.findData(next((k for k, v in DESIGN_SETTINGS.items() if v == saved), saved))
        if saved_design >= 0:
            self.design.setCurrentIndex(saved_design)
        self.apply_preset(self.preset.currentText())
        self.load_catalogue()

    def show_status(self, text):
        self.status.setText(text)
        self.status.setVisible(bool(text) and not self.tabs.currentIndex())

    def change_view(self, index):
        self.left_pages.setCurrentIndex(min(index, 2))
        self.folder_panel.setVisible(index < 2)
        self.tools.right.setVisible(index >= 2)
        if index >= 2:
            self.preview_caption.setText(("System Preview", "Tray Preview", "Theme Preview")[index - 2])
            self.preview_mode.hide()
            self.catalogue_mode.hide()
            self.status.hide()
            self.tools.open(index)
            return
        self.preview_caption.setText("Folder Preview")
        for widget in (self.editor, self.install_button, *self.colour_controls):
            widget.setVisible(index == 0)
        self.theme_grid.setColumnStretch(0, 0 if index else 1)
        self.theme_grid.setColumnStretch(2, 0 if index else 1)
        self.theme_grid.addWidget(self.target_label, 7 if index else 6, 0, 1, 1 if index else 3)
        self.theme_grid.addWidget(self.target_theme, 7, index, 1, 1 if index else 2)
        self.match_ink.setVisible(bool(index))
        self.target_label.setText("Theme" if index else "&Install Target")
        self.preview_mode.setVisible(bool(index))
        self.catalogue_mode.setVisible(not index)
        self.update_save_action()
        self.status.setVisible(index == 0 and bool(self.status.text()))
        if index or self.browsing_grid():
            self.load_installed()
        else:
            self.refresh_preview()

    def load_installed(self):
        if not self.tabs.currentIndex() and not self.browsing_grid():
            return
        try:
            paths = installation.installed_icons(self.target_theme.currentData())
            self.installed_error = ""
        except (ValueError, OSError) as error:
            self.installed_error = str(error)
            paths = {}
        self.saved_icons = paths
        if self.browsing_grid():
            self.sync_rows()
            self.refresh_preview()
            self.update_actions()
            return
        with QSignalBlocker(self.installed):
            self.installed.clear()
            # Let Qt own the rows from creation so PySide can safely clear them on reload.
            self.installed.addItems(sorted(paths))
            for index in range(self.installed.count()):
                item = self.installed.item(index)
                path, _, label = paths[item.text()]
                item.setIcon(QIcon(str(path)))
                item.setData(SLUG, str(path))
                item.setData(DISPLAY_NAME, label)
                item.setToolTip(str(path))
        self.filter_installed()

    def filter_installed(self):
        query = self.installed_search.text().casefold().replace(" ", "")
        visible = []
        for index in range(self.installed.count()):
            item = self.installed.item(index)
            label = item.data(DISPLAY_NAME) or self.installed_grid.itemDelegate().displayText(item.text(), self.locale())
            item.setHidden(query not in item.text().casefold() and query not in label.casefold().replace(" ", ""))
            self.installed_grid.setRowHidden(index, item.isHidden())
            if not item.isHidden():
                visible.append(item)
        if self.installed.currentItem() not in visible:
            self.installed.setCurrentItem(visible[0] if visible else None)
        self.installed_summary = f"{len(visible):,} of {self.installed.count():,} installed icons"
        self.installed_count.setText(self.installed_summary)
        self.update_management()
        self.refresh_preview()

    def update_management(self):
        count = sum(not item.isHidden() for item in self.installed.selectedItems())
        for action in (self.edit_icon, self.rename_icon, self.duplicate_icon, self.apply_folder):
            action.setEnabled(count == 1)
        self.remove_icons.setEnabled(count > 0)
        self.add_small.setEnabled(count > 0)
        self.match_ink.setEnabled(count > 0)

    def eventFilter(self, target, event):
        kind = event.type()
        if kind not in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop, QEvent.Type.ContextMenu):
            return super().eventFilter(target, event)
        if not self.tabs.currentIndex() or self.busy:
            return False
        context = kind == QEvent.Type.ContextMenu
        pos = event.pos() if context else event.position().toPoint()
        if target is self.preview:
            item = self.installed.currentItem()
        else:
            view = self.installed if target is self.installed.viewport() else self.installed_grid
            item = self.installed.item(view.indexAt(pos).row())
        if context:
            if item is None or item.isHidden():
                return False
            self.installed.setCurrentItem(item)
            menu = QMenu(self)
            menu.addAction(self.apply_folder.text(), self.choose_folder)
            menu.exec(event.globalPos())
            menu.deleteLater()
            return True
        event.ignore()
        urls = event.mimeData().urls()
        if (len(urls) != 1 or not urls[0].isLocalFile() or urls[0].host()
                or not event.possibleActions() & Qt.DropAction.CopyAction):
            return True
        folder = Path(urls[0].toLocalFile())
        if not folder.is_absolute() or not folder.is_dir():
            return True
        if item is not None and not item.isHidden():
            self.installed.setCurrentItem(item)
            if kind == QEvent.Type.Drop and not self.apply_to_folder(item.text(), folder):
                return True
        elif kind != QEvent.Type.DragEnter:
            return True
        # Never report a move to the drag source. The folder stays in its original location.
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        return True

    def choose_folder(self):
        selected = [item.text() for item in self.installed.selectedItems() if not item.isHidden()]
        if len(selected) != 1:
            return
        folder = QFileDialog.getExistingDirectory(self, "Apply to Folder", str(Path.home()))
        if folder:
            self.apply_to_folder(selected[0], Path(folder))

    def apply_to_folder(self, stem, folder):
        theme = self.target_theme.currentData()
        try:
            info = self.saved_icons.get(stem)
            if not info or installation.installed_icons(theme).get(stem) != info:
                raise ValueError("The installed icon changed. Refresh the theme and try again.")
            icon = stem if theme.name == self.active_theme_name else str(info[0])
            set_folder_icon(folder, icon)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "Apply to Folder", str(error))
            return False
        text = f"Applied to {folder.name or folder}"
        self.installed_count.setText(self.installed_count.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, self.installed_count.width()))
        self.applied_timer.start(3000)
        return True

    def manage_icons(self, action):
        theme = self.target_theme.currentData()
        selected = {item.text(): self.saved_icons[item.text()] for item in self.installed.selectedItems()
                    if not item.isHidden()}
        if not theme or not selected:
            return
        stem = next(iter(selected))
        path, _, label = selected[stem]
        label = label or self.installed_grid.itemDelegate().displayText(stem, self.locale())
        try:
            if action == "small":
                count = generate.add_small_icons(theme, selected)
                self.installed_count.setText(f"Added {count:,} new 16×16 files")
                self.applied_timer.start(3000)
                return
            if action == "ink":
                _, _, _, ink = artwork.theme_artwork(theme)
                result = installation.change_icons(theme, selected, edit=lambda root: artwork.match_ink(root, ink))
            elif action == "remove":
                names = label if len(selected) == 1 else f"{len(selected)} selected icons"
                answer = QMessageBox.question(self, "Remove Icons",
                    f"Permanently remove {names} from {theme.name} in all sizes?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
                if answer != QMessageBox.StandardButton.Yes:
                    return
                result = installation.change_icons(theme, selected, remove=True)
            elif action == "rename":
                name, ok = QInputDialog.getText(self, "Rename Icon", "Folder Name", text=label)
                if not ok:
                    return
                result = installation.change_icons(theme, selected, name=name.strip())
            else:
                duplicate = action == "duplicate"
                dialog = InstalledEditor(self, path, label, theme, duplicate)
                try:
                    if not dialog.exec():
                        return
                    name = dialog.name.text().strip() if duplicate else None
                    result = installation.change_icons(theme, selected, name=name, duplicate=duplicate, edit=dialog.apply)
                finally:
                    dialog.deleteLater()
        except (OSError, ValueError, TypeError, KeyError, ET.ParseError) as error:
            QMessageBox.warning(self, "Installed Icons", str(error))
            return
        self.load_installed()
        if result:
            items = self.installed.findItems(result, Qt.MatchFlag.MatchExactly)
            if items:
                if items[0].isHidden():
                    self.installed_search.clear()
                self.installed.setCurrentItem(items[0])
                self.installed_grid.scrollTo(self.installed.indexFromItem(items[0]))

    def open_catalogue(self):
        name = self.source.currentText()
        if name in COLLECTIONS:
            path, _ = QFileDialog.getOpenFileName(self, "Open Iconify collection", str(Path.home()), "Iconify JSON (*.json)")
            if path:
                self.catalogues[ICONIFY] = Path(path)
                if name == ICONIFY:
                    self.load_catalogue()
                else:
                    self.source.setCurrentText(ICONIFY)
            return
        start = self.catalogues[name]
        folder = QFileDialog.getExistingDirectory(self, f"Open {name} SVG directory",
                                                   str(start if start.is_dir() else Path.home()))
        if not folder:
            return
        source = Path(folder)
        subdir = {DASHBOARD: "svg", LOBE: "packages/static-svg/icons", THESVG: "public/icons"}.get(name, "icons")
        if (source / subdir).is_dir():
            source /= subdir
        try:
            valid = generate.svg_sources(source, KINDS[name])
        except ValueError as error:
            self.show_status(str(error))
            return
        if not valid:
            self.show_status(f"Choose a {name} checkout or its {subdir} directory.")
            return
        self.catalogues[name] = source
        self.load_catalogue()

    def import_svg(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Import SVG emblem", str(Path.home()), "SVG (*.svg)")
        if not filename:
            return
        source = Path(filename)
        directory = self.catalogues[MY_SVGS]
        try:
            data = source.read_bytes()
            generate.external_mark(data)
            slug = re.sub(r"[^a-z0-9]+", "-", source.stem.lower()).strip("-")[:72] or "emblem"
            directory.mkdir(parents=True, exist_ok=True)
            destination = directory / (slug + ".svg")
            suffix = 2
            while destination.exists() and destination.read_bytes() != data:
                destination = directory / f"{slug}-{suffix}.svg"
                suffix += 1
            if not destination.exists():
                with destination.open("xb") as stream:
                    stream.write(data)
        except (OSError, ValueError, KeyError, ET.ParseError) as error:
            self.show_status(f"Couldn't import {source.name}: {error}")
            return
        self.variant.setCurrentIndex(0)
        self.search.clear()
        if self.source.currentText() == MY_SVGS:
            self.load_catalogue()
        else:
            self.source.setCurrentText(MY_SVGS)
        for item in self.items():
            if item.data(SLUG) == (MY_SVGS, destination.stem):
                item.setCheckState(CHECKED)
                self.icons.setCurrentItem(item)
                self.icons.scrollToItem(item)
                break

    def load_catalogue(self):
        self.thumbnail.cache_clear()
        name = self.source.currentText()
        self.search_timer.stop()
        self.more_results.hide()
        self.search.setPlaceholderText("Search local icons and Iconify" if name == ALL else
                                       "Search all Iconify icon sets" if name == ONLINE else "Search by name or slug")
        location = self.catalogues.get(name)
        self.browse.setEnabled(location is not None and name != MY_SVGS)
        self.browse.setToolTip(str(location) if location else "")
        errors = self.results.open(name)
        with QSignalBlocker(self.icons):
            # Drop Qt's hidden-row bookkeeping before removing large filtered catalogues.
            self.icons.reset()
            self.icons.clear()
            if not self.results.online:
                for key, label in self.results.labels.items():
                    self.add_result(key, label)
        self.filter_icons()
        if errors:
            self.show_status(" · ".join(errors))
        elif not self.results.online:
            empty = "Import an SVG to create a folder emblem." if name == MY_SVGS else f"Open a catalogue for {name}."
            self.show_status("" if self.results.labels else empty)

    def add_result(self, key, label):
        source, slug = key
        self.icons.addItem(f"{label} · {source}" if self.source.currentText() == ALL else label)
        item = self.icons.item(self.icons.count() - 1)
        item.setData(SLUG, key)
        item.setToolTip(slug)
        item.setCheckState(CHECKED if key in self.results.checked else Qt.CheckState.Unchecked)

    def items(self):
        return (self.icons.item(index) for index in range(self.icons.count()))

    def filter_icons(self):
        query = self.search.text().strip()
        self.failed_tiles.clear()
        browse = self.catalogue_mode.currentIndex() == 0 and self.source.currentText() == ALL
        self.search_token = self.results.filter(query, self.variant.currentText() if self.variant.currentIndex() else "",
                                                browse=browse)
        with QSignalBlocker(self.icons):
            if self.results.online:
                self.icons.clear()
                for key, label in self.results.matches.items():
                    self.add_result(key, label)
        if self.results.online:
            self.search_timer.stop()
            self.more_results.hide()
            self.show_status("Searching Iconify…" if query else "" if browse else "Enter a name to search.")
            if query:
                self.search_timer.start()
        self.sync_rows()
        self.update_actions()
        self.refresh_preview()

    def search_iconify(self):
        self.iconify.search(self.search_token, self.search.text().strip())

    def search_more(self):
        self.more_results.setEnabled(False)
        self.show_status("Loading more Iconify results…")
        self.iconify.search(self.search_token, self.search.text().strip(), expand=True)

    def show_search_results(self, token, names, has_more, error):
        added = self.results.merge(token, names, self.iconify.colour_sets)
        if added is None:
            return
        if error:
            self.more_results.setEnabled(True)
            self.show_status(f"Iconify search failed: {error}")
            return
        self.more_results.setVisible(has_more)
        self.more_results.setEnabled(has_more)
        with QSignalBlocker(self.icons):
            for key in added:
                self.add_result(key, key[1])
        self.show_status("" if self.results.matches else "No matches found.")
        self.sync_rows()
        self.refresh_preview()
        self.update_actions()

    def browsing_grid(self):
        return not self.tabs.currentIndex() and self.catalogue_mode.currentIndex() == 0

    def change_catalogue_mode(self):
        if self.browsing_grid():
            self.load_installed()
            if self.source.currentText() == ALL and not self.search.text().strip() and not self.results.matches:
                self.filter_icons()
        else:
            self.sync_rows()
            self.refresh_preview()
            self.update_actions()

    def sync_rows(self):
        grid = self.browsing_grid()
        self.available = set(self.results.available(self.saved_icons)) if grid else self.results.matches.keys()
        rows = self.results.matches if self.results.online else self.results.labels
        with QSignalBlocker(self.icons):
            for row, key in enumerate(rows):
                hidden = key not in self.available
                if self.icons.isRowHidden(row) != hidden:
                    self.icons.setRowHidden(row, hidden)
                if grid and self.catalogue_grid.isRowHidden(row) != hidden:
                    self.catalogue_grid.setRowHidden(row, hidden)
            current = self.icons.currentItem()
            if current is None or current.isHidden():
                first = next((i for i, key in enumerate(rows) if key in self.available), -1)
                self.icons.setCurrentRow(first)

    def toggle_tile(self, index):
        item = self.icons.item(index.row())
        item.setCheckState(Qt.CheckState.Unchecked if item.checkState() == CHECKED else CHECKED)

    def selection_changed(self, item):
        self.results.check(item.data(SLUG), item.checkState() == CHECKED)
        self.update_actions()

    def check_catalogue(self, state):
        if self.browsing_grid() and state == CHECKED:
            self.results.checked.update(self.available)
        else:
            self.results.check_all(state == CHECKED)
        with QSignalBlocker(self.icons):
            for item in self.items():
                item.setCheckState(CHECKED if item.data(SLUG) in self.results.checked else Qt.CheckState.Unchecked)
        self.update_actions()

    def update_actions(self):
        checked = len(self.results.checked)
        matches = len(self.results.matches)
        found = f"{matches:,} results" if self.results.online else f"{matches:,} of {self.icons.count():,} icons"
        if self.browsing_grid():
            found = f"{len(self.available):,} available"
        self.count.setText(f"{found} · {checked:,} selected")
        self.target_theme.setToolTip(self.target_theme.currentText())
        ready = checked > 0 and self.base_path is not None and not self.busy
        self.install_button.setEnabled(ready and self.target_theme.currentData() is not None)
        self.update_save_action()
        self.select_all.setText("Select Results" if self.results.results_only else "Select All")
        self.select_all.setEnabled(self.results.can_select)
        if self.browsing_grid():
            self.select_all.setText("Select Grid")
            self.select_all.setEnabled(bool(self.available - self.results.checked))
        self.clear.setEnabled(bool(checked))
        self.splitter.setEnabled(not self.busy)

    def update_save_action(self):
        original = tuple(colour.lower() for colour in (*self.theme_colours, self.theme_ink))
        edited = tuple(field.text().strip().lower() for field, _ in self.colour_fields)
        for (_, picker), colour in zip(self.colour_fields, edited):
            swatch = QPixmap(picker.iconSize())
            fill = QColor(colour) if artwork.HEX.fullmatch(colour) else QColor("#656d7c")
            swatch.fill(fill)
            painter = QPainter(swatch)
            painter.setPen(QColor(0, 0, 0, 90) if fill.lightness() > 128 else QColor(255, 255, 255, 90))
            painter.drawRect(swatch.rect().adjusted(0, 0, -1, -1))
            painter.end()
            picker.setIcon(QIcon(swatch))
        self.save_theme_button.setVisible(not self.tabs.currentIndex() and bool(self.base_svg and all(original)))
        self.save_theme_button.setEnabled(not self.busy and all(artwork.HEX.fullmatch(colour) for colour in edited))

    def theme_stamp(self):
        try:
            stat = os.stat(self.kdeglobals)
            return stat.st_ino, stat.st_mtime_ns
        except OSError:
            return None

    def check_theme_file(self):
        if self.isVisible() and self.theme_stamp() != self.last_theme_stamp:
            self.desktop_changed()

    def desktop_changed(self):
        self.last_theme_stamp = self.theme_stamp()
        if self.last_theme_stamp and self.kdeglobals not in self.theme_watch.files():
            self.theme_watch.addPath(self.kdeglobals)
        # The desktop can exhaust the per-user inotify limit.
        if self.theme_watch.files() or (not self.last_theme_stamp and self.theme_watch.directories()):
            self.theme_poll.stop()
        else:
            self.theme_poll.start()
        config = QSettings(self.kdeglobals, QSettings.Format.IniFormat)
        config.sync()
        name = config.value("Icons/Theme") or QIcon.themeName()
        if name != getattr(self, "active_theme_name", None):
            self.active_theme_name = name
            self.load_targets()
        theme = self.base_themes.get(name)
        if theme and not artwork.base_folders(theme):
            parents = installation.theme_index(theme).get("Icon Theme", "Inherits", fallback="").split(",")
            theme = next((path for parent in parents if (path := self.base_themes.get(parent.strip())) and
                          artwork.base_folders(path)), None)
        self.desktop_base = theme or (artwork.DEFAULT_THEME if artwork.DEFAULT_THEME.is_dir() else None)
        accent = kde_colour(config.value("AccentColor"))
        self.accent_colour = (accent if accent.isValid() else self.palette().color(QPalette.ColorRole.Accent)).name()
        self.thumbnail.cache_clear()
        self.sync_appearance()
        if not hasattr(self, "base_svg") or self.base_theme.currentIndex() == 0:
            self.load_base()
        else:
            self.refresh_preview()
            self.update_actions()

    def sync_appearance(self):
        config = QSettings(self.kdeglobals, QSettings.Format.IniFormat)
        style = workspace_style(QApplication.palette(), config)
        if style != self.styleSheet():
            self.setStyleSheet(style)

    def scan_themes(self, selected):
        system_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
        self.base_themes = themes(Path(p) / "icons" for p in system_dirs.split(":") if p) | themes(self.user_roots)
        with QSignalBlocker(self.base_theme):
            self.base_theme.clear()
            self.base_theme.addItem("Desktop")
            for name, path in sorted(self.base_themes.items()):
                if artwork.base_folders(path):
                    self.base_theme.addItem(name, path)
            base_index = self.base_theme.findText(selected)
            self.base_theme.setCurrentIndex(max(0, base_index))

    def load_targets(self):
        selected = self.target_theme.currentText() if self.target_theme.currentIndex() > 0 else ""
        writable = {}
        for name, path in themes(self.user_roots).items():
            try:
                if os.access(path, os.W_OK) and installation.install_folders(path):
                    writable[name] = path
            except (ConfigError, UnicodeError):
                continue
        active = writable.pop(self.active_theme_name, None)
        label = f"Current theme ({self.active_theme_name})" if active else "Current theme unavailable for writing"
        with QSignalBlocker(self.target_theme):
            self.target_theme.clear()
            self.target_theme.addItem(label, active)
            for name, path in sorted(writable.items()):
                self.target_theme.addItem(name, path)
            self.target_theme.setCurrentIndex(max(0, self.target_theme.findText(selected)))

        self.load_installed()

    def load_base(self):
        self.thumbnail.cache_clear()
        theme = self.base_theme.currentData() or self.desktop_base
        self.base_theme.setToolTip(theme.name if theme else "")
        self.base_path = theme
        self.design_changed = False
        self.base_svg = ""
        self.theme_colours = ("", "")
        self.theme_ink = "#1d344f"
        self.base_error = "Choose an installed Papirus base theme."
        if theme:
            try:
                self.base_svg, original, self.theme_colours, self.theme_ink = artwork.theme_artwork(theme)
                if theme != getattr(self, "palette_theme", None):
                    self.palette_theme = theme
                    with QSignalBlocker(self.design):
                        self.design.setCurrentIndex(self.design.findData(original))
                design = self.design.currentData()
                self.design_changed = original != design
                self.base_svg = artwork.design_base(self.base_svg, design)
            except (OSError, ValueError, ET.ParseError) as error:
                self.base_svg = ""
                self.base_path = None
                self.base_error = str(error)
        if self.preset.currentText() in (THEME, ACCENT):
            self.apply_preset(self.preset.currentText())
        else:
            self.refresh_preview()
        self.update_actions()

    def apply_preset(self, name):
        self.thumbnail.cache_clear()
        colours = self.custom if name == CUSTOM else PRESETS.get(name, (*self.theme_colours, self.theme_ink))
        for index, ((field, picker), colour) in enumerate(zip(self.colour_fields, colours)):
            field.setText(colour)
            field.setEnabled(name != ACCENT or index == 2)
            picker.setEnabled(field.isEnabled())
        self.update_save_action()
        self.refresh_preview()

    def palette_values(self):
        face, tab, ink = (field.text().strip().lower() for field, _ in self.colour_fields)
        name = self.preset.currentText()
        fixed = name != ACCENT and (name != THEME or self.design_changed)
        folder = (face, tab) if fixed else ()
        if any(not artwork.HEX.fullmatch(colour) for colour in (*folder, ink)):
            raise ValueError("Enter colours as #RRGGBB.")
        return folder, ink

    def colour_edited(self):
        if self.preset.currentText() != ACCENT:
            with QSignalBlocker(self.preset):
                self.preset.setCurrentText(CUSTOM)
            self.custom = [field.text() for field, _ in self.colour_fields]
        self.update_save_action()
        self.refresh_preview()

    def pick_colour(self, field):
        initial = QColor(field.text())
        colour = QColorDialog.getColor(initial if initial.isValid() else QColor("white"), self, field.accessibleName())
        if colour.isValid():
            field.setText(colour.name())
            self.colour_edited()

    def toggle_adjustments(self, expanded):
        self.adjust.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self.adjustments.setVisible(expanded)
        self.fit_button.setVisible(expanded)
        self.reset_placement.setVisible(expanded)

    def adjust_emblem(self):
        item = self.icons.currentItem()
        if item is not None:
            key = self.results.identity(item.data(SLUG))
            self.placements[key] = self.adjustments.values()
            self.refresh_preview()

    def fit_emblem(self, mode):
        key = self.icons.currentItem().data(SLUG)
        identity = self.results.identity(key)
        try:
            self.fits[identity] = self.adjustments.fit(self.emblem_svg(key), mode, self.fits.get(identity))
        except (OSError, ValueError, KeyError, ET.ParseError) as error:
            self.show_status(str(error))
            return
        self.placements[identity] = self.adjustments.values()
        self.thumbnail.cache_clear()
        self.refresh_preview()

    def reset_emblem(self):
        item = self.icons.currentItem()
        if item is not None:
            identity = self.results.identity(item.data(SLUG))
            self.placements.pop(identity, None)
            self.fits.pop(identity, None)
            self.thumbnail.cache_clear()
            self.refresh_preview()

    def rename_folder(self, text):
        key = self.icons.currentItem().data(SLUG)
        identity = self.results.identity(key)
        text = text.strip()
        if text and text != self.results.matches[key]:
            self.folder_names[identity] = text
        else:
            self.folder_names.pop(identity, None)

    def finish_name(self):
        item = self.icons.currentItem()
        if item is not None and not self.tabs.currentIndex():
            key = item.data(SLUG)
            self.folder_name.setText(self.folder_names.get(self.results.identity(key), self.results.matches.get(key, "")))

    def toggle_monochrome(self, checked):
        identity = self.results.identity(self.icons.currentItem().data(SLUG))
        if checked:
            self.mono_emblems.add(identity)
        else:
            self.mono_emblems.discard(identity)
        self.thumbnail.cache_clear()
        self.refresh_preview()

    def emblem_svg(self, key):
        name, slug = key
        if name == ONLINE:
            return generate.external_mark(self.iconify.icon_path(slug))
        return self.results.loaded[name].mark(slug)

    def folder_svg(self, key, mark, placement, folder, ink):
        name = key[0]
        return artwork.render(self.base_svg, mark, ink, self.preset.currentText() == ACCENT, folder,
                              preview_accent=self.accent_colour, placement=placement,
                              fit=self.fits.get(self.results.identity(key)),
                              monochrome=self.results.identity(key) in self.mono_emblems,
                              preserve_emblem=name == ONLINE or self.results.loaded[name].preserve).encode()

    def render_thumbnail(self, key, placement, folder, ink, scale):
        svg = self.folder_svg(key, self.emblem_svg(key), placement, folder, ink)
        pixels = QPixmap(round(64 * scale), round(64 * scale))
        pixels.fill(Qt.GlobalColor.transparent)
        with QPainter(pixels) as painter:
            QSvgRenderer(svg).render(painter)
        pixels.setDevicePixelRatio(scale)
        return QIcon(pixels)

    def tile_icon(self, key):
        name, slug = key
        if name == ONLINE and not self.iconify.icon_path(slug).is_file():
            if slug not in self.failed_tiles and len(self.iconify.pending) < 6:
                self.iconify.fetch(slug)
            return QIcon.fromTheme("image-missing" if slug in self.failed_tiles else "folder")
        placement = self.placements.get(self.results.identity(key), artwork.DEFAULT_PLACEMENT)
        try:
            return self.thumbnail(key, placement, *self.palette_values(), self.devicePixelRatioF())
        except (OSError, ValueError, TypeError, KeyError, ET.ParseError):
            return QIcon.fromTheme("image-missing")

    def refresh_preview(self):
        if self.tabs.currentIndex() >= 2:
            return
        self.folder_name.hide()
        self.preview_name.show()
        self.editor.setVisible(not self.tabs.currentIndex() and not self.browsing_grid())
        if self.browsing_grid() and self.base_svg and self.results.matches:
            if self.available:
                self.preview_pages.setCurrentWidget(self.catalogue_grid)
                self.catalogue_grid.viewport().update()
            else:
                self.preview_pages.setCurrentIndex(0)
                self.preview.load(b"")
                self.preview_name.setText("All matching icons are already installed.")
            return
        show_grid = (self.tabs.currentIndex() and self.preview_mode.currentIndex() == 0
                     and self.installed.currentItem() is not None)
        self.preview_pages.setCurrentIndex(int(show_grid))
        item = self.icons.currentItem()
        self.preview.load(b"")
        if self.tabs.currentIndex():
            item = self.installed.currentItem()
            if item is None:
                message = "No installed icons match." if self.installed.count() else "No icons installed by this app in this theme."
                self.preview_name.setText(self.installed_error or message)
                return
            self.preview.load(str(item.data(SLUG)))
            self.preview.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
            label = item.data(DISPLAY_NAME) or item.text()
            self.preview_name.setText(label if self.preview.renderer().isValid() else "Unable to load the saved SVG.")
            return
        ready = bool(self.base_svg and item is not None and not item.isHidden())
        self.adjust.setEnabled(ready)
        self.adjustments.setEnabled(ready)
        self.fit_button.setEnabled(False)
        self.reset_placement.setEnabled(False)
        if not ready:
            self.monochrome.hide()
            self.preview_name.setText("No icons match the search." if self.results.loaded else "Choose an icon catalogue.")
            if self.source.currentText() in (ONLINE, ALL):
                self.preview_name.setText("Choose a search result to preview it.")
            if not self.base_svg:
                self.preview_name.setText(self.base_error)
            return
        try:
            key = item.data(SLUG)
            name, slug = key
            placement = self.placements.get(self.results.identity(key), artwork.DEFAULT_PLACEMENT)
            self.adjustments.set_values(placement)
            self.reset_placement.setEnabled(placement != artwork.DEFAULT_PLACEMENT or self.results.identity(key) in self.fits)
            if name == ONLINE:
                path = self.iconify.icon_path(slug)
                if not path.is_file():
                    self.monochrome.hide()
                    self.preview_name.setText(f"Loading {slug}…")
                    self.iconify.fetch(slug)
                    return
            mark = self.emblem_svg(key)
            self.fit_button.setEnabled(True)
            self.monochrome.setVisible(name != SIMPLE and coloured_emblem(mark))
            self.monochrome.setChecked(self.results.identity(key) in self.mono_emblems)
            self.preview.load(self.folder_svg(key, mark, placement, *self.palette_values()))
            self.preview.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
            self.preview_name.hide()
            self.finish_name()
            self.folder_name.show()
        except (OSError, ValueError, TypeError, KeyError, ET.ParseError) as error:
            self.monochrome.hide()
            self.preview_name.setText(str(error))

    def install(self):
        self.generate("--install", self.target_theme.currentData())

    def icon_downloaded(self, name, error):
        item = self.icons.currentItem()
        if self.browsing_grid():
            if error:
                self.failed_tiles.add(name)
            self.catalogue_grid.viewport().update()
        elif not self.tabs.currentIndex() and item is not None and item.data(SLUG) == (ONLINE, name):
            if error:
                self.preview_name.setText(f"Couldn't load {name}: {error}")
            else:
                self.refresh_preview()
        if self.download_job is None or name not in self.download_pending:
            return
        self.download_pending.discard(name)
        if error or not self.download_pending:
            job = self.download_job
            self.download_job = None
            self.busy = False
            if error:
                self.show_status(f"Couldn't download {name}: {error}")
                self.update_actions()
            else:
                self.generate(*job)

    def save_theme(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Save as New Theme")
        form = QFormLayout(dialog)
        name = QLineEdit()
        name.setPlaceholderText("Solar Gold")
        name.setMaxLength(72)
        name.setMinimumWidth(240)
        name.setAccessibleName("Theme Name")
        row = QHBoxLayout()
        row.addWidget(QLabel("Papirus"))
        row.addWidget(name)
        form.addRow(caption("&Name", name), row)
        variant = QComboBox()
        variant.addItems(["Dark", "Light"])
        variant.setCurrentText(theme.default_variant(self.base_path).title())
        form.addRow("&Variant", variant)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if not dialog.exec():
            return
        try:
            directory = theme.theme_name(name.text())
        except ValueError as error:
            self.show_status(str(error))
            return
        if directory in self.base_themes:
            self.show_status("That theme already exists. Choose another name or add icons to it.")
            return
        self.generate("--save-theme", self.user_roots[0] / directory, variant.currentText().lower())

    def generate(self, action, target, variant=None):
        if self.busy or target is None:
            return
        try:
            folder, ink = self.palette_values()
        except ValueError as error:
            self.show_status(str(error))
            return
        selected = sorted(self.results.checked)
        if not selected and not variant:
            return
        batches = {}
        for source, slug in selected:
            identity = self.results.identity((source, slug))
            batches.setdefault(source, {})[slug] = {
                "placement": self.placements.get(identity, artwork.DEFAULT_PLACEMENT),
                "name": self.folder_names.get(identity, ""),
                "fit": self.fits.get(identity),
                "monochrome": identity in self.mono_emblems,
            }
        missing = {slug for slug in batches.get(ONLINE, []) if not self.iconify.icon_path(slug).is_file()}
        if missing:
            self.download_pending = missing
            self.download_job = (action, target, variant)
            self.busy = True
            self.show_status(f"Downloading {len(missing):,} Iconify emblems…")
            self.update_actions()
            for slug in missing:
                self.iconify.fetch(slug)
            return
        args = ["--generate", "--base-theme",
                str(self.base_path), "--design", self.design.currentData(), action, str(target), "--batch"]
        payload = []
        for source, slugs in batches.items():
            directory = self.iconify.directory if source == ONLINE else self.results.loaded[source].directory
            payload.append((KINDS.get(source, "iconify"), str(directory), slugs))
        if variant:
            args.extend(("--theme-name", target.name, "--theme-variant", variant))
            folder = folder or self.theme_colours
        if folder:
            args.extend(("--palette", *folder, ink))
        else:
            args.extend(("--emblem-colour", ink))
            if self.preset.currentText() == THEME:
                args.append("--fixed")
        self.busy = True
        self.show_status(f"Creating {target.name} ({variant.title()})…" if variant else
                         f"Generating {len(selected):,} folder icons…")
        self.target = target
        self.saved_theme = target.name if variant else None
        self.update_actions()
        if not getattr(sys, "frozen", False):
            self.process.setWorkingDirectory(str(generate.ROOT.parent))
            args[:0] = ["-B", "-m", "papirus_folder_extras"]
        self.process.start(sys.executable, args)
        self.process.write(json.dumps(payload).encode())
        self.process.closeWriteChannel()

    def generated(self, exit_code):
        if exit_code == 0:
            result = json.loads(bytes(self.process.readAllStandardOutput()))
            message = f"Added {result['icons']:,} folder icons to {self.target.name} in {result['files']:,} SVG files."
            if not self.saved_theme and self.browsing_grid():
                self.load_installed()
            if self.saved_theme:
                self.base_themes[self.target.name] = self.target
                self.base_theme.addItem(self.target.name, self.target)
                self.load_targets()
                self.preset.setCurrentText(THEME)
                message = f"Saved {self.saved_theme}. Choose it in System Settings → Icons."
        else:
            errors = bytes(self.process.readAllStandardError()).decode(errors="replace").strip()
            message = errors.splitlines()[-1] if errors else "The generator exited before completing."
        self.show_status(message)
        self.busy = False
        self.update_actions()

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.show_status(self.process.errorString())
            self.busy = False
            self.update_actions()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
            return
        design = self.design.currentData()
        for key, value in (("source", self.source.currentText()), ("catalogue", str(self.catalogues[SIMPLE])),
                           ("dashboard", str(self.catalogues[DASHBOARD])), ("iconify", str(self.catalogues[ICONIFY])),
                           ("lobe", str(self.catalogues[LOBE])), ("thesvg", str(self.catalogues[THESVG])),
                           ("design", DESIGN_SETTINGS.get(design, design)),
                           ("palette_mode", self.preset.currentText()),
                           ("base_override", self.base_theme.currentText() if self.base_theme.currentIndex() else ""),
                           ("custom", self.custom)):
            self.settings.setValue(key, value)
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(FLATPAK_ID if in_flatpak() else APP_ID)
    app.setWindowIcon(QIcon(str(APP_ICON)))
    window = FolderExtras(QSettings("Papirus Folder Extras", "Folder Extras"))
    window.show()
    return app.exec()
