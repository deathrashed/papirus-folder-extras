"""System, Tray and Themes pages of the icon workspace."""
from configparser import Error as ConfigError
from pathlib import Path
from xml.etree import ElementTree as ET

from PySide6.QtCore import QObject, QSignalBlocker, QSize, Qt, QThread
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import artwork, installation, library, overrides, plasma, theme, tray

ERRORS = (OSError, ValueError, RuntimeError, ConfigError, ET.ParseError, KeyError, TypeError)
CENTER = Qt.AlignmentFlag.AlignCenter


def label(text="", role=None):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(True)
    return widget


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for widget in widgets:
        layout.addWidget(widget, 1)
    return layout


def panel(widget):
    widget.setObjectName("workspacePanel")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(10, 10, 10, 10)
    layout.setSpacing(8)
    return layout


def listing(name):
    view = QListWidget()
    view.setObjectName("catalogueList")
    view.setAccessibleName(name)
    view.setIconSize(QSize(32, 32))
    view.setUniformItemSizes(True)
    return view


class Task(QThread):
    def __init__(self, job, parent):
        super().__init__(parent)
        self.job = job
        self.error = None

    def run(self):
        try:
            self.value = self.job()
        except Exception as error:  # noqa: BLE001 — report worker failures to the GUI thread
            self.error = str(error) or type(error).__name__


class Tools(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.left = QWidget()
        left = panel(self.left)
        self.theme = QComboBox()
        self.theme.setAccessibleName("Theme")
        self.theme.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.category = QComboBox()
        self.category.addItems(["System Icons", "Applications"])
        self.category.setAccessibleName("Icon Type")
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Filter entries")
        self.items = listing("Icons and themes")
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.count = label("", "muted")
        self.refresh = QPushButton("Refresh")
        self.create = QPushButton("New Theme…")
        self.duplicate = QPushButton("Duplicate…")
        self.tray_button = QPushButton("Enable Tray…")
        self.tray_enabled = False
        self.kde_style = QCheckBox("KDE Style")
        self.kde_style.setToolTip("Match the panel colour across tray apps. Keep custom icons, alerts and badges.")
        self.kde_style.setEnabled(False)
        self.kde_style.clicked.connect(self.toggle_style)
        left.addWidget(self.theme)
        left.addWidget(self.category)
        left.addWidget(self.search)
        left.addWidget(self.items, 1)
        left.addLayout(row(self.count, self.kde_style))
        left.addLayout(row(self.refresh, self.tray_button, self.create, self.duplicate))

        self.right = QFrame()
        right = panel(self.right)
        self.title = label("", "heading")
        self.subtitle = label("", "muted")
        right.addWidget(self.title)
        right.addWidget(self.subtitle)
        self.preview = QWidget()
        tiles = QHBoxLayout(self.preview)
        tiles.setContentsMargins(0, 0, 0, 0)
        self.images = []
        for caption in ("Current", "Replacement"):
            layout = QVBoxLayout()
            image = label()
            image.setAlignment(CENTER)
            image.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            image.setMinimumHeight(76)
            title = label(caption, "muted")
            title.setAlignment(CENTER)
            layout.addWidget(image, 1)
            if caption == "Replacement":
                self.tile = QPushButton("+")
                self.tile.setObjectName("chooseTile")
                self.tile.setFixedSize(108, 108)
                self.tile.setAccessibleName("Choose Replacement SVG")
                self.tile.setToolTip("Choose SVG…")
                self.tile.clicked.connect(self.pick)
                layout.addWidget(self.tile, 1, CENTER)
            layout.addWidget(title)
            tiles.addLayout(layout, 1)
            self.images.append(image)
        right.addWidget(self.preview, 1)
        self.edit = QWidget()
        edit = QVBoxLayout(self.edit)
        edit.setContentsMargins(0, 0, 0, 0)
        self.replacement = QLineEdit()
        self.replacement.setPlaceholderText("Search by icon name")
        self.replacement.setAccessibleName("Replacement icon name")
        self.replacement.setClearButtonEnabled(True)
        self.choose = QPushButton("Choose SVG…")
        self.match = QLineEdit()
        self.match.setAccessibleName("Tray rule match")
        self.match.setPlaceholderText("Exact tray application name or title")
        edit.addWidget(label("Replacement Icon", "heading"))
        picker = QHBoxLayout()
        picker.addWidget(self.replacement, 1)
        picker.addWidget(self.choose)
        edit.addLayout(picker)
        self.match_title = label("Tray Rule")
        self.scope = QComboBox()
        self.scope.addItems(["This Image", "All States"])
        self.scope.setAccessibleName("Tray Replacement Scope")
        self.scope.currentIndexChanged.connect(self.change_scope)
        edit.addLayout(row(self.match_title, self.scope))
        edit.addWidget(self.match)
        self.note = label("", "muted")
        edit.addWidget(self.note)
        self.apply = QPushButton("Apply Icon")
        self.apply.setObjectName("primaryAction")
        self.reset = QPushButton("Reset")
        edit.addLayout(row(self.reset, self.apply))
        right.addWidget(self.edit)
        self.details = QWidget()
        details = QVBoxLayout(self.details)
        details.setContentsMargins(0, 0, 0, 0)
        self.sample = []
        strip = QHBoxLayout()
        for _ in range(6):
            image = label()
            image.setAlignment(CENTER)
            strip.addWidget(image, 1)
            self.sample.append(image)
        details.addLayout(strip)
        self.result = label("Theme Health", "heading")
        details.addWidget(self.result)
        self.problems = listing("Health report")
        self.problems.setWordWrap(True)
        self.problems.setUniformItemSizes(False)
        details.addWidget(self.problems, 1)
        self.check = QPushButton("Check Health")
        self.update = QPushButton("Update…")
        self.repair = QPushButton("Repair…")
        self.export = QPushButton("Export…")
        self.export.setObjectName("primaryAction")
        details.addLayout(row(self.check, self.repair, self.update, self.export))
        right.addWidget(self.details, 1)
        self.message = label("", "muted")
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        right.addWidget(self.message)
        self.message.hide()
        self.current = None
        self.mode = 0
        self.rows = []
        self.selection = None
        self.theme.currentIndexChanged.connect(self.switch_theme)
        self.category.currentIndexChanged.connect(self.populate)
        self.search.textChanged.connect(self.filter)
        self.items.currentRowChanged.connect(self.select)
        self.refresh.clicked.connect(self.reload)
        self.choose.clicked.connect(self.pick)
        self.replacement.textChanged.connect(self.lookup)
        self.apply.clicked.connect(self.apply_icon)
        self.reset.clicked.connect(lambda: self.apply_icon(True))
        self.tray_button.clicked.connect(self.toggle_tray)
        self.create.clicked.connect(lambda: self.new_theme(False))
        self.duplicate.clicked.connect(lambda: self.new_theme(True))
        self.check.clicked.connect(self.check_theme)
        self.repair.clicked.connect(lambda: self.rebuild("Repair"))
        self.update.clicked.connect(lambda: self.rebuild("Update"))
        self.export.clicked.connect(self.export_theme)

    def status(self, message=""):
        self.message.setText(message)
        self.message.setVisible(bool(message))

    def start(self, message, job, done):
        if self.window.busy:
            return
        self.window.busy = True
        self.window.splitter.setEnabled(False)
        self.status(message)
        self.task_mode = self.mode
        self.done = done
        self.task = Task(job, self)
        self.task.finished.connect(self.finish)
        self.task.start()

    def finish(self):
        task = self.task
        task.deleteLater()
        self.window.busy = False
        self.window.update_actions()
        if self.task_mode != self.mode:
            return
        self.status(task.error or "")
        if not task.error:
            try:
                self.done(task.value)
            except ERRORS as error:
                self.status(str(error))

    def open(self, mode, selected=None):
        self.mode = mode
        w = self.window
        with QSignalBlocker(self.search):
            self.search.clear()
        self.search.setPlaceholderText(["Search system icons", "Search tray apps", "Search themes"][mode-2])
        self.theme.setVisible(mode != 4)
        self.category.setVisible(mode == 2)
        self.tray_button.setVisible(mode == 3)
        self.kde_style.setVisible(mode == 3)
        self.create.setVisible(mode == 4)
        self.duplicate.setVisible(mode == 4)
        self.preview.setVisible(mode != 4)
        self.edit.setVisible(mode != 4)
        self.details.setVisible(mode == 4)
        selected = selected or self.theme.currentData() or w.target_theme.currentData() or w.base_path
        with QSignalBlocker(self.theme):
            self.theme.clear()
            for name, path in sorted(w.base_themes.items()):
                if artwork.base_folders(path) or (path / library.METADATA).is_file():
                    self.theme.addItem(name, path)
            self.theme.setCurrentIndex(max(0, self.theme.findText(selected.name) if selected else 0))
        self.populate()

    def writable(self):
        path = self.theme.currentData()
        return bool(path and path.parent in [root.resolve() for root in self.window.user_roots]
                    and not path.is_symlink())

    def switch_theme(self):
        if self.mode != 4:
            self.set_completer()
            self.fill(self.rows, self.items.currentRow())

    def reload(self):
        if self.mode == 4:
            self.saved(self.theme.currentData(), "")
        else:
            self.populate()

    def populate(self):
        self.status()
        self.set_completer()
        if self.mode == 4:
            self.fill([(self.theme.itemText(i), self.theme.itemData(i)) for i in range(self.theme.count())],
                      self.theme.currentIndex())
        elif self.mode == 3:
            self.fill([])
            self.start("Reading the system tray…", lambda: (tray.discover(), plasma.enabled()), self.tray_items)
        elif self.category.currentIndex():
            self.search.setPlaceholderText("Search applications")
            self.start("Reading desktop entries…", overrides.applications,
                       lambda apps: self.fill([(name, ("apps", key)) for name, key in apps]))
        else:
            self.search.setPlaceholderText("Search system icons")
            self.fill(list(overrides.SYSTEM.items()))

    def set_completer(self):
        if self.mode == 4 or not self.theme.currentData():
            return
        names = set()
        path = self.theme.currentData()
        roots = [path]
        try:
            if not library.complete(path):
                roots.append(theme.variant_path(path, theme.default_variant(path)))
        except ERRORS:
            pass
        for root in roots:
            for section in ("22x22/panel", "48x48/apps", "48x48/places", "48x48/devices", "pfe/panel"):
                names.update(p.stem for p in (root / section).glob("*.svg"))
        if self.replacement.completer():
            self.replacement.completer().deleteLater()
        completer = QCompleter(sorted(names), self.replacement)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.replacement.setCompleter(completer)

    def tray_items(self, result):
        items, enabled = result
        self.set_tray_enabled(enabled)
        self.fill([(f"{item.title}  ·  {item.kind if item.role == 'Normal' else item.role}", item)
                   for item in items])
        if not items:
            self.status("No running tray apps found. Start an app and click Refresh.")

    def row_icon(self, data):
        if self.mode == 4:
            icon = overrides.icon_path(data, "places", "folder")
            return QIcon(str(icon)) if icon else QIcon()
        target = self.theme.currentData()
        if self.mode == 3:
            icon = overrides.icon_path(target, "panel", data.key)
            if not icon and data.fingerprint:
                icon = overrides.icon_path(target, "panel", data.app_key)
            if not icon and data.kind == "Theme":
                icon = overrides.icon_path(target, "apps", data.icon)
            if icon:
                return QIcon(str(icon))
            if not data.image.isNull():
                return QIcon(QPixmap.fromImage(data.image))
            return QIcon.fromTheme(data.icon) if data.kind == "Theme" else QIcon()
        group, name = data
        if group == "apps":
            path = target / "pfe/apps" / (name + ".svg") if target and overrides.ICON_NAME.fullmatch(name) else None
            return QIcon(str(path)) if path and path.is_file() else QIcon.fromTheme(name)
        icon = overrides.icon_path(target, group, name)
        return QIcon(str(icon)) if icon else QIcon.fromTheme(name)

    def fill(self, rows, selected=0):
        self.rows = rows
        with QSignalBlocker(self.items):
            self.items.clear()
            self.items.addItems([row[0] for row in rows])
            for i, (title, data) in enumerate(rows):
                item = self.items.item(i)
                item.setToolTip(title)
                try:
                    item.setIcon(self.row_icon(data))
                except (ConfigError, UnicodeError):
                    item.setToolTip("Invalid index.theme")
            self.items.setCurrentRow(selected if rows else -1)
        self.filter()
        self.select(self.items.currentRow())

    def filter(self):
        query = self.search.text().casefold()
        visible = []
        for i, (title, _) in enumerate(self.rows):
            hide = query not in title.casefold()
            self.items.item(i).setHidden(hide)
            if not hide:
                visible.append(i)
        self.count.setText(f"{len(visible):,} of {len(self.rows):,} " + {2: "icons", 3: "tray icons", 4: "themes"}[self.mode])
        if self.items.currentRow() not in visible:
            self.items.setCurrentRow(visible[0] if visible else -1)

    def change_scope(self, scope):
        self.select(self.items.currentRow(), all_states=bool(scope), keep_replacement=True)

    def select(self, index, *, all_states=False, keep_replacement=False):
        self.status()
        self.current = None
        self.images[0].clear()
        if not keep_replacement:
            self.replacement.clear()
            self.selection = None
            self.images[1].clear()
            self.images[1].hide()
            self.tile.show()
        self.tile.setEnabled(False)
        self.edit.setEnabled(False)
        self.details.setEnabled(index >= 0)
        self.duplicate.setEnabled(index >= 0)
        self.subtitle.clear()
        self.scope.hide()
        self.match.hide()
        self.match_title.hide()
        if index < 0:
            self.title.setText("No Selection")
            self.note.clear()
            self.details.setVisible(False)
            return
        title, data = self.rows[index]
        self.title.setText(title)
        try:
            if self.mode == 4:
                self.details.show()
                self.theme.setCurrentIndex(index)
                self.show_theme(data)
                return
            target = self.theme.currentData()
            if not target:
                self.status("Create a theme first.")
                return
            if self.mode == 3:
                rules = tray.rules(target)
                group, name = "panel", data.key
                status = "Needs Attention" if data.status == "NeedsAttention" else data.status
                source = data.icon if data.kind == "Theme" else data.kind
                self.subtitle.setText("  ·  ".join(filter(None, [status, data.role, source])))
                note = "Only this icon name changes. Click Refresh when the app changes state to see its other icons."
                if data.kind != "Theme" and data.role != "Overlay":
                    all_states = all_states or not data.fingerprint
                    if all_states:
                        name = data.app_key
                    with QSignalBlocker(self.scope):
                        self.scope.setCurrentIndex(int(all_states))
                    self.scope.setEnabled(bool(data.fingerprint))
                    self.scope.show()
                    self.match.show()
                    self.match_title.show()
                    self.match_title.setText("App Name or Title" if all_states else "Image SHA1")
                    field = "description" if all_states else "match"
                    default = data.title if all_states else data.fingerprint
                    self.match.setPlaceholderText("Exact app name or title" if all_states else "40-character icon SHA1")
                    self.match.setText(next((r[field] for r in rules if r["icon"] == name), default))
                    note = ("Applies to all states without a specific image rule. This can hide new notifications."
                            if all_states else "Refresh when the icon changes to configure another state.")
                    if not self.tray_enabled:
                        note += " Click Enable Tray to use file and embedded replacements."
            else:
                group, name = data
                self.subtitle.setText(name)
                note = "Reset removes your replacement and reveals the theme’s original icon."
            current = overrides.icon_path(target, group, name)
            icon = QIcon(str(current)) if current else self.items.item(index).icon()
            if not icon.isNull():
                self.images[0].setPixmap(icon.pixmap(136, 136))
            else:
                self.images[0].setText("No Preview")
            if self.mode == 3 and data.role == "Overlay" and data.kind != "Theme":
                note = "The app draws this overlay. It cannot be replaced separately by a theme."
            elif not overrides.ICON_NAME.fullmatch(name):
                note = "This launcher uses a fixed path. Choose a named application icon to replace it in a theme."
            elif not self.writable():
                note = "Read-only theme. Use New Theme in Themes to create a writable copy."
            else:
                self.current = group, name
                self.edit.setEnabled(True)
                self.tile.setEnabled(True)
                self.apply.setEnabled(bool(self.selection))
                self.reset.setEnabled((target / "pfe" / group / (name + ".svg")).is_file())
            self.note.setText(note)
        except ERRORS as error:
            self.status(str(error))

    def lookup(self, text):
        self.selection = None
        self.apply.setEnabled(False)
        self.images[1].hide()
        self.tile.show()
        if self.current and overrides.ICON_NAME.fullmatch(text):
            for group in ("panel", "apps", "places", "devices"):
                path = overrides.icon_path(self.theme.currentData(), group, text)
                if path:
                    self.preview_file(path)
                    break

    def preview_file(self, path):
        try:
            with path.open("rb") as stream:
                data = stream.read(4 * 1024 * 1024 + 1)
            overrides.validate_svg(data)
            if not QSvgRenderer(data).isValid():
                raise ValueError("Could not preview this SVG.")
            self.tile.hide()
            self.images[1].show()
            self.images[1].setPixmap(QIcon(str(path)).pixmap(136, 136))
            self.selection = data
            self.apply.setEnabled(True)
            self.status()
        except ERRORS as error:
            self.status(str(error))

    def pick(self):
        name, _ = QFileDialog.getOpenFileName(self.window, "Choose SVG", "", "SVG Icons (*.svg)")
        if name:
            self.lookup("")
            with QSignalBlocker(self.replacement):
                self.replacement.setText(Path(name).name)
            self.preview_file(Path(name))

    def apply_icon(self, reset=False):
        target = self.theme.currentData()
        if not self.current or not self.writable() or (not reset and not self.selection):
            return
        group, name = self.current
        try:
            item = self.rows[self.items.currentRow()][1]
            use_rule = self.mode == 3 and item.kind != "Theme"
            data = None if reset else self.selection
            all_states = use_rule and self.scope.currentIndex() == 1
            if use_rule:
                match = self.match.text().strip()
                tray.replace(target, name, match if all_states else item.title, data,
                             fingerprint=None if reset or all_states else match.lower())
            else:
                overrides.replace_icon(target, group, name, data)
            self.items.currentItem().setIcon(self.row_icon(item))
            self.select(self.items.currentRow(), all_states=all_states)
            message = "Original icon restored." if reset else f"Icon saved in {target.name}."
            if use_rule and not reset:
                if target.name != self.window.active_theme_name:
                    message += f" Select {target.name} in System Settings → Icons."
                if not self.tray_enabled:
                    message += " Click Enable Tray to apply replacements."
            self.status(message)
            self.window.thumbnail.cache_clear()
        except ERRORS as error:
            self.status(str(error))

    def set_tray_enabled(self, enabled):
        self.tray_enabled = enabled
        self.kde_style.setEnabled(enabled)
        self.kde_style.setChecked(plasma.kde_style())
        self.tray_button.setText("Disable Tray…" if enabled else "Enable Tray…")

    def toggle_style(self, checked):
        self.kde_style.setChecked(not checked)

        def updated(on):
            self.kde_style.setChecked(on)
            self.status("KDE Style enabled on all tray panels." if on else "KDE Style disabled.")

        self.start("Updating tray style…", lambda: plasma.set_kde_style(checked), updated)

    def toggle_tray(self):
        enable = not self.tray_enabled
        prompt = ("Add the bundled hidden widget to each Plasma panel with a System Tray? "
                  "It displays file and embedded replacements for your active icon theme."
                  if enable else "Remove the Papirus Folder Extras widget from your panels? "
                  "Your saved rules and named icons will stay in place.")
        if QMessageBox.question(self.window, "Tray Icons", prompt) != QMessageBox.StandardButton.Yes:
            return

        def updated(enabled):
            self.set_tray_enabled(enabled)
            self.select(self.items.currentRow(), all_states=self.scope.currentIndex() == 1, keep_replacement=True)
            self.status("Tray replacements enabled." if enabled else "Tray replacements disabled.")

        self.start("Updating Plasma panels…", lambda: plasma.configure(enable), updated)

    def show_theme(self, path):
        self.title.setToolTip(str(path))
        for image in self.sample:
            image.clear()
        try:
            index = installation.theme_index(path)
        except (ConfigError, UnicodeError):
            self.repair.setEnabled(False)
            self.update.setEnabled(False)
            self.create.setEnabled(False)
            self.duplicate.setEnabled(False)
            self.export.setEnabled(False)
            self.report(library.health(path))
            return
        self.create.setEnabled(True)
        self.export.setEnabled(True)
        managed = self.writable() and (path / library.METADATA).is_file()
        self.repair.setEnabled(managed)
        self.update.setEnabled(managed)
        kind = "Complete" if library.complete(path) else "Folder Overlay"
        self.subtitle.setText("  ·  ".join([theme.default_variant(path).title(), kind,
                                           "User Theme" if self.writable() else "System Theme"]))
        samples = [("places", "folder"), ("places", "user-home"), ("places", "folder-pictures"),
                   ("places", "folder-documents"), ("places", "user-trash"), ("devices", "computer")]
        for image, (group, name) in zip(self.sample, samples):
            icon = overrides.icon_path(path, group, name)
            image.setPixmap(QIcon(str(icon)).pixmap(52, 52) if icon else QPixmap())
            image.setToolTip(name)
        self.result.setText("Theme Health")
        self.problems.clear()
        self.problems.addItems([f"{len(overrides.entries(index)):,} registered directories",
                                f"Inherits {index.get('Icon Theme', 'Inherits', fallback='no additional themes')}",
                                "Check Health scans for broken links, missing sizes and damaged SVGs."])
        if not managed:
            self.problems.addItem("Use New Theme to create an editable copy for updates and repairs.")

    def check_theme(self):
        target = self.theme.currentData()
        self.start("Checking artwork, sizes and links…", lambda: library.health(target), self.report)

    def report(self, problems):
        count = len(problems)
        result = ("1 Issue" if count == 1 else f"{count:,} Issues") if count else "Passed"
        self.result.setText(f"Theme Health · {result}")
        self.problems.clear()
        self.problems.addItems(problems or ["No issues found."])
        for i in range(self.problems.count()):
            item = self.problems.item(i)
            item.setToolTip(item.text())

    def new_theme(self, duplicate):
        base = self.theme.currentData()
        if not base:
            self.status("Install Papirus first.")
            return
        dialog = QDialog(self.window)
        dialog.setWindowTitle("Duplicate Theme" if duplicate else "New Theme")
        layout = QFormLayout(dialog)
        layout.addRow("Base Theme", label(base.name))
        field = QLineEdit()
        field.setMaxLength(72)
        field.setMinimumWidth(220)
        field.setPlaceholderText("Solar Gold")
        layout.addRow("Papirus", field)
        mode = QComboBox()
        mode.addItems(["Dark", "Light"])
        mode.setCurrentText(theme.default_variant(base).title())
        if not duplicate:
            layout.addRow("Variant", mode)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if not dialog.exec():
            return
        try:
            name = theme.theme_name(field.text())
            if name in self.window.base_themes:
                raise ValueError("Choose an unused theme name.")
        except ValueError as error:
            self.status(str(error))
            return
        target = self.window.user_roots[0] / name
        variant = mode.currentText().lower()
        self.start(f"Creating {name}…",
                   lambda: library.duplicate(base, target) if duplicate else library.create(base, target, variant),
                   lambda _: self.saved(target, f"Saved {name}. Choose it in System Settings → Icons."))

    def saved(self, target, message):
        w = self.window
        w.scan_themes(w.base_theme.currentText())
        w.load_targets()
        w.thumbnail.cache_clear()
        w.load_base()
        self.open(4, target)
        self.status(message)

    def rebuild(self, action):
        target = self.theme.currentData()
        if not self.writable():
            return
        if QMessageBox.question(self.window, action + " Theme",
                                f"Rebuild {target.name} from installed Papirus? Your app icons and replacements will be kept. "
                                "Manual file edits may be replaced. The current theme will be backed up.") != QMessageBox.StandardButton.Yes:
            return
        self.start(f"Rebuilding {target.name}…", lambda: library.rebuild(target),
                   lambda backup: self.saved(target, f"{action} complete. Backup saved at {backup}"))

    def export_theme(self):
        target = self.theme.currentData()
        name, _ = QFileDialog.getSaveFileName(self.window, "Export Theme", str(Path.home() / (target.name + ".tar.gz")),
                                              "Theme Archive (*.tar.gz)")
        if name:
            archive = Path(name if name.endswith(".tar.gz") else name + ".tar.gz")
            self.start("Packaging theme…", lambda: library.export(target, archive),
                       lambda _: self.status(f"Exported {archive}"))
