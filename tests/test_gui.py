import json
import os
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QLabel,
    QLineEdit,
)
from test_generate import BASE, ICON, make_theme, make_variants


class GuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from papirus_folder_extras.gui import FolderExtras

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        make_variants(self.root / "system")
        env = patch.dict(os.environ, {"XDG_DATA_HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root),
                                      "XDG_DATA_DIRS": str(self.root / "system")})
        env.start()
        self.addCleanup(env.stop)
        self.theme = self.root / "icons" / "Demo"
        self.places = make_theme(self.theme)
        (self.root / "kdeglobals").write_text("[Icons]\nTheme=Demo\n")
        self.catalogue = self.root / "papirus-folder-extras" / "simple-icons" / "icons"
        self.catalogue.mkdir(parents=True)
        for slug, title in (("example", "Example Brand"), ("another", "Another Brand"), ("last_brand", "Last Brand")):
            (self.catalogue / f"{slug}.svg").write_text(ICON.replace("Example Brand", title))
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.window = FolderExtras(settings)
        self.addCleanup(self.window.close)
        self.window.show()
        self.window.base_theme.setCurrentText("Demo")

    def test_fresh_profile_searches_without_bundled_icons(self):
        from papirus_folder_extras.gui import FolderExtras

        self.catalogue.rename(self.root / "unused")
        window = FolderExtras(QSettings(str(self.root / "fresh.ini"), QSettings.Format.IniFormat))
        self.addCleanup(window.close)
        self.assertEqual(window.source.currentText(), "Search all")
        self.assertEqual(window.source.findText("Curated folders"), -1)
        window.catalogue_mode.setCurrentIndex(0)
        self.assertEqual(window.icons.count(), 0)
        self.assertTrue(window.import_button.isEnabled())

    def save_theme(self, window, name, mode="Dark"):
        def accept(dialog):
            dialog.findChild(QLineEdit).setText(name)
            dialog.findChild(QComboBox).setCurrentText(mode)
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, "exec", accept):
            window.save_theme_button.click()

    def wait_for_job(self):
        for _ in range(300):
            if self.window.install_button.isEnabled():
                return
            QTest.qWait(20)
        self.fail(self.window.status.text())

    def test_folder_name_follows_emblem_and_is_saved_without_replacing_stock(self):
        w = self.window
        field = w.folder_name
        self.assertEqual(field.text(), "Another Brand")
        QTest.mouseClick(field, Qt.MouseButton.LeftButton)
        field.selectAll()
        QTest.keyClicks(field, "My API Docs")
        QTest.keyClick(field, Qt.Key.Key_Return)
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        w.icons.setCurrentRow(1)
        self.assertEqual(field.text(), "Example Brand")
        w.icons.item(1).setCheckState(Qt.CheckState.Checked)
        w.search.setText("another")
        self.assertEqual(field.text(), "My API Docs")
        stock = self.places / "folder-my-api-docs.svg"
        stock.write_text(BASE)
        w.install_button.click()
        self.wait_for_job()
        self.assertIn("overwrite", w.status.text())
        self.assertEqual(stock.read_text(), BASE)
        self.assertFalse((self.places / "folder-extra-example.svg").exists())
        field.selectAll()
        QTest.keyClicks(field, "Other API Docs")
        w.install_button.click()
        self.wait_for_job()
        self.assertTrue((self.places / "folder-other-api-docs.svg").is_file(), w.status.text())
        self.assertTrue((self.places / "folder-extra-example.svg").is_file())
        w.tabs.setCurrentIndex(1)
        w.installed_search.setText("Other API")
        self.assertEqual(w.installed.currentItem().text(), "folder-other-api-docs")
        w.preview_mode.setCurrentIndex(1)
        self.assertEqual(w.preview_name.text(), "Other API Docs")
        w.tabs.setCurrentIndex(0)
        field.selectAll()
        QTest.keyClick(field, Qt.Key.Key_Backspace)
        QTest.keyClick(field, Qt.Key.Key_Return)
        self.assertEqual(field.text(), "Another Brand")

    def test_catalogue_grid_filters_installed_and_toggles_the_same_checks(self):
        w = self.window
        w.folder_name.selectAll()
        QTest.keyClicks(w.folder_name, "My API")
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        w.install_button.click()
        self.wait_for_job()
        w.clear.click()
        w.catalogue_mode.setCurrentIndex(0)
        QTest.qWait(50)
        grid = w.catalogue_grid
        self.assertTrue(grid.isVisible())
        self.assertTrue(grid.isRowHidden(0))
        self.assertTrue(w.icons.item(0).isHidden())
        self.assertFalse(grid.isRowHidden(1))
        self.assertEqual(grid.verticalScrollBar().sizeHint().width(), w.installed_grid.verticalScrollBar().sizeHint().width())
        position = grid.visualRect(grid.model().index(1, 0)).center()
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=position)
        self.assertEqual(w.icons.item(1).checkState(), Qt.CheckState.Checked)
        self.assertTrue(w.install_button.isEnabled())
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=position)
        self.assertEqual(w.icons.item(1).checkState(), Qt.CheckState.Unchecked)
        QTest.keyClick(grid, Qt.Key.Key_Space)
        self.assertEqual(w.icons.item(1).checkState(), Qt.CheckState.Checked)
        w.search.setText("last")
        self.assertTrue(grid.isRowHidden(1))
        w.select_all.click()
        self.assertEqual([i.checkState() == Qt.CheckState.Checked for i in w.items()], [False, True, True])
        w.search.clear()
        w.install_button.click()
        self.wait_for_job()
        self.assertIn("already installed", w.preview_name.text())
        other = self.root / "icons/Other"
        make_theme(other)
        w.target_theme.addItem("Other", other)
        w.target_theme.setCurrentText("Other")
        self.assertTrue(grid.isVisible())
        self.assertFalse(grid.isRowHidden(0))
        imported = self.root / "papirus-folder-extras/custom-svg"
        imported.mkdir()
        (imported / "logo.svg").write_text(ICON)
        w.source.setCurrentText("Search all")
        self.assertEqual(w.icons.count(), 4)
        self.assertIn("logo · My SVGs", [item.text() for item in w.items()])
        w.icons.setCurrentRow(2)
        chosen = w.icons.currentItem().text().split(" · ")[0]
        w.catalogue_mode.setCurrentIndex(1)
        self.assertTrue(w.preview.isVisible())
        self.assertEqual(w.folder_name.text(), chosen)

    def test_grid_recognises_legacy_icons_and_single_keeps_them_editable(self):
        w = self.window
        legacy = BASE.replace('<path ', '<!-- Papirus Folder Extras | managed --><path ')
        (self.places / "folder-extra-example.svg").write_text(legacy)
        w.catalogue_mode.setCurrentIndex(0)
        self.assertTrue(w.icons.item(1).isHidden())
        self.assertFalse(w.icons.item(0).isHidden())
        w.catalogue_mode.setCurrentIndex(1)
        self.assertFalse(w.icons.item(1).isHidden())

    def test_catalogue_grid_only_renders_visible_folders_and_tracks_colour_changes(self):
        from papirus_folder_extras import artwork
        w = self.window
        for i in range(240):
            (self.catalogue / f"brand-{i:03}.svg").write_text(ICON)
        w.load_catalogue()
        with patch.object(artwork, "render", wraps=artwork.render) as render:
            w.catalogue_mode.setCurrentIndex(0)
            QTest.qWait(100)
            grid = w.catalogue_grid
            self.assertGreater(render.call_count, 1)
            self.assertLess(render.call_count, 50)
            before = grid.viewport().grab().toImage()
            count = render.call_count
            grid.viewport().repaint()
            self.assertEqual(render.call_count, count)
            w.preset.setCurrentText("Forest Green")
            QTest.qWait(50)
            self.assertNotEqual(grid.viewport().grab().toImage(), before)
            count = render.call_count
            grid.scrollToBottom()
            QTest.qWait(50)
            self.assertGreater(render.call_count, count)
            self.assertLess(render.call_count - count, 50)

    def test_workspace_uses_short_title_case_headings(self):
        w = self.window
        titles = {label.text().replace("&", "") for label in w.findChildren(QLabel) if label.isVisible()}
        self.assertTrue({"Folder Preview", "Folder Colours", "Base Theme", "Install Target"} <= titles, titles)
        self.assertEqual(w.adjust.text(), "Placement")
        w.tabs.setCurrentIndex(1)
        self.assertEqual(w.target_label.text(), "Theme")

    def test_installed_grid_shares_selection_search_and_saved_preview(self):
        w = self.window
        legacy = BASE.replace('<path ', '<!-- Papirus Folder Extras | managed --><path ')
        for name, colour in (("archlinux", "#11aa77"), ("vscode", "#aa4455")):
            (self.places / f"folder-{name}.svg").write_text(legacy.replace("#5294e2", colour))
        w.tabs.setCurrentIndex(1)
        self.app.processEvents()
        grid = w.installed_grid
        self.assertTrue(grid.isVisible())
        self.assertEqual(grid.model().rowCount(), 2)
        first, second = (grid.model().index(row, 0) for row in range(2))
        self.assertEqual(grid.visualRect(first).top(), grid.visualRect(second).top())
        self.assertGreater(grid.visualRect(second).left(), grid.visualRect(first).left())
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=grid.visualRect(second).center())
        self.assertEqual(w.installed.currentRow(), 1)
        QTest.keyClick(grid, Qt.Key.Key_Return)
        self.assertTrue(w.preview.isVisible())
        self.assertEqual(self.pixel(w.preview.renderer(), 18, 27), "#aa4455")
        w.preview_mode.setCurrentIndex(0)
        w.installed.setCurrentRow(0)
        self.assertEqual(grid.currentIndex(), first)
        w.installed_search.setText("VS Code")
        self.assertTrue(grid.isRowHidden(0))
        self.assertFalse(grid.isRowHidden(1))
        self.assertEqual(grid.currentIndex(), second)
        w.installed_search.setText("missing")
        self.assertTrue(w.preview_name.isVisible())
        self.assertIn("No installed icons", w.preview_name.text())
        w.installed_search.clear()
        self.assertTrue(grid.isVisible())
        w.tabs.setCurrentIndex(0)
        self.assertTrue(w.preview.isVisible())
        self.assertFalse(w.preview_mode.isVisible())

    def test_installed_lists_saved_art_once_per_target_and_preserves_catalogue(self):
        window = self.window
        (self.theme / "scalable").symlink_to("48x48", target_is_directory=True)
        legacy = BASE.replace('<path ', '<!-- Papirus Folder Extras | managed --><path ').replace("#5294e2", "#11aa77")
        (self.places / "folder-legacy.svg").write_text(legacy)
        (self.places / "folder-stock.svg").write_text(BASE)
        window.icons.item(0).setCheckState(Qt.CheckState.Checked)
        window.install_button.click()
        self.wait_for_job()
        window.tabs.setCurrentIndex(1)
        self.assertFalse(window.install_button.isVisible())
        self.assertEqual(window.installed.count(), 2)
        window.installed_search.setText("legacy")
        self.assertEqual(window.installed.currentItem().text(), "folder-legacy")
        self.assertEqual(self.pixel(window.preview.renderer(), 18, 27), "#11aa77")
        other = self.root / "icons/Other"
        make_theme(other)
        window.target_theme.addItem("Other", other)
        window.target_theme.setCurrentText("Other")
        self.assertEqual(window.installed.count(), 0)
        self.assertFalse(window.preview.renderer().isValid())
        window.tabs.setCurrentIndex(0)
        self.assertEqual(window.icons.item(0).checkState(), Qt.CheckState.Checked)
        self.assertTrue(window.preview.renderer().isValid())

    def pixel(self, renderer, x, y):
        image = QImage(48, 48, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        return image.pixelColor(x, y).name()

    def test_placement_follows_each_emblem_through_preview_install_and_reset(self):
        w = self.window
        self.assertFalse(w.zoom.isVisible())
        w.adjust.click()
        self.assertTrue(w.zoom.isVisible())
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        w.zoom.setValue(50)
        w.offset_x.setValue(8)
        w.offset_y.setValue(-6)
        w.rotation.setValue(45)
        self.assertEqual(self.pixel(w.preview.renderer(), 32, 23), "#1d344f")
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#5294e2")
        w.icons.setCurrentRow(1)
        self.assertEqual(w.zoom.value(), 100)
        w.offset_y.setValue(5)
        w.icons.item(1).setCheckState(Qt.CheckState.Checked)
        w.icons.setCurrentRow(0)
        self.assertEqual(w.rotation.value(), 45)
        w.install_button.click()
        self.wait_for_job()
        installed = QSvgRenderer(str(self.places / "folder-extra-another.svg"))
        for renderer in (w.preview.renderer(), installed):
            self.assertEqual(self.pixel(renderer, 32, 23), "#1d344f")
            self.assertEqual(self.pixel(renderer, 24, 29), "#5294e2")
            self.assertEqual(self.pixel(renderer, 36, 27), "#5294e2")
        second = QSvgRenderer(str(self.places / "folder-extra-example.svg"))
        self.assertEqual(self.pixel(second, 24, 39), "#1d344f")
        w.reset_placement.click()
        self.assertEqual([x.value() for x in (w.zoom, w.offset_x, w.offset_y, w.rotation)], [100, 0, 0, 0])
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#1d344f")
        w.icons.setCurrentRow(1)
        self.assertEqual(w.offset_y.value(), 5)

    def test_smart_fit_uses_visible_pixels_and_follows_the_emblem(self):
        w = self.window
        source = self.root / "Padded.svg"
        source.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 90">'
                          '<rect width="90" height="90" opacity="0"/>'
                          '<rect x="10" y="20" width="20" height="10" fill="#ff7700"/></svg>')
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "")):
            w.import_button.click()
        w.adjust.click()
        self.assertTrue(w.fit_button.isVisible())
        actions = {a.text(): a for a in w.fit_button.menu().actions()}
        def pixel(x, y):
            return self.pixel(w.preview.renderer(), x, y)
        self.assertEqual(pixel(24, 29), "#5294e2")
        actions["Auto Centre"].trigger()
        self.assertEqual(pixel(24, 29), "#ff7700")
        self.assertEqual(pixel(29, 29), "#5294e2")
        actions["Fit to Width"].trigger()
        self.assertEqual(pixel(31, 29), "#ff7700")
        self.assertEqual(pixel(35, 29), "#5294e2")
        self.assertEqual(pixel(24, 35), "#5294e2")
        actions["Fit to Height"].trigger()
        self.assertEqual(pixel(24, 36), "#ff7700")
        self.assertEqual(pixel(39, 29), "#ff7700")
        w.rotation.setValue(90)
        actions["Fit to Area"].trigger()
        self.assertEqual(pixel(24, 36), "#ff7700")
        self.assertEqual(pixel(31, 29), "#5294e2")
        w.source.setCurrentText("Simple Icons")
        self.assertFalse(w.reset_placement.isEnabled())
        w.source.setCurrentText("My SVGs")
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(pixel(24, 36), "#ff7700")
        w.install_button.click()
        self.wait_for_job()
        saved = self.places / "folder-extra-custom-padded.svg"
        self.assertEqual(self.pixel(QSvgRenderer(str(saved)), 24, 36), "#ff7700")
        w.reset_placement.click()
        self.assertEqual(pixel(24, 29), "#5294e2")

    def test_fit_includes_translucent_artwork_and_ignores_empty_pixels(self):
        from papirus_folder_extras.placement import visible_fit

        faded = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect width="9" height="6" opacity=".2"/></svg>'
        self.assertEqual(visible_fit(faded, 0, "Fit to Area"), (4.5, 3, 2))
        with self.assertRaisesRegex(ValueError, "no visible artwork"):
            visible_fit(faded.replace(".2", "0"), 0, "Fit to Area")

    def test_installed_editor_keeps_fitting_and_edits_both_accent_colours(self):
        from papirus_folder_extras import artwork
        from papirus_folder_extras.installed_editor import InstalledEditor

        path = self.places / "folder-dynamic.svg"
        mark = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect x="14" y="18" width="6" height="6"/></svg>'
        path.write_text(artwork.render(BASE, mark, "#ffffff", True, fit=(17, 21, 3), placement=(100, 1, 2, 0)))
        editor = InstalledEditor(self.window, path, "Dynamic", self.theme, False)
        self.addCleanup(editor.close)
        self.assertEqual(self.pixel(editor.preview.renderer(), 25, 31), "#000000")
        editor.colour_fields[0].setText("#008833")
        editor.colour_fields[1].setText("#ffff00")
        editor.colour_fields[2].setText("#aa55ee")
        self.assertTrue(editor.save.isEnabled(), editor.error.text())
        self.assertEqual(self.pixel(editor.preview.renderer(), 7, 27), "#008833")
        self.assertEqual(self.pixel(editor.preview.renderer(), 7, 7), "#ffff00")
        self.assertEqual(self.pixel(editor.preview.renderer(), 25, 31), "#aa55ee")

    def test_installed_editor_handles_legacy_artwork_and_restores_defaults(self):
        from PySide6.QtWidgets import QDialog

        w = self.window
        legacy = BASE.replace('<path ', '<!-- Papirus Folder Extras | managed --><path ').replace(
            '</svg>', '<g transform="scale(1)" color="#1d344f">'
            '<rect x="22" y="27" width="4" height="4" fill="#1d344f"/></g></svg>')
        path = self.places / "folder-legacy.svg"
        path.write_text(legacy)
        w.tabs.setCurrentIndex(1)
        w.preview_mode.setCurrentIndex(1)

        def edit(dialog):
            dialog.placement.offset_x.setValue(7)
            self.assertEqual(self.pixel(dialog.preview.renderer(), 31, 29), "#1d344f")
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, "exec", edit):
            w.edit_icon.click()
        self.assertEqual(self.pixel(w.preview.renderer(), 31, 29), "#1d344f")
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#5294e2")

        def restore(dialog):
            self.assertEqual(dialog.placement.offset_x.value(), 7)
            dialog.restore.click()
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, "exec", restore):
            w.edit_icon.click()
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#1d344f")
        self.assertEqual(self.pixel(w.preview.renderer(), 31, 29), "#5294e2")
        self.assertEqual((self.places / "folder.svg").read_text(), BASE)

    def test_edit_preserves_native_mx_emblem_position_with_kde_accent(self):
        from papirus_folder_extras import artwork
        from papirus_folder_extras.installed_editor import InstalledEditor

        path = self.places / "folder-native.svg"
        base = (Path(artwork.__file__).parent / "assets/alternative.svg").read_text()
        mark = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect x="22" y="27" width="4" height="4" fill="#f00"/></svg>'
        path.write_text(artwork.render(base, mark, "#ffffff", True))
        editor = InstalledEditor(self.window, path, "Native", self.theme, False)
        self.addCleanup(editor.close)
        self.assertEqual(self.pixel(editor.preview.renderer(), 33, 31), "#ff0000")

    def test_small_places_icon_uses_the_theme_text_colour_and_no_folder(self):
        places = self.theme / "16x16/places"
        places.mkdir(parents=True)
        (places / "folder.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
            '<defs><style id="current-color-scheme">.ColorScheme-Text { color:#dfdfdf; }</style></defs>'
            '<path fill="currentColor" class="ColorScheme-Text" d="M0 0H16V16H0Z"/></svg>')
        (self.catalogue / "another.svg").write_text(ICON.replace("h24v24", "h24v12"))
        w = self.window
        w.design.setCurrentText("Alternative")
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        w.offset_x.setValue(15)
        w.install_button.click()
        self.wait_for_job()
        path = places / "folder-extra-another.svg"
        self.assertTrue(path.is_file(), w.status.text())
        renderer = QSvgRenderer(str(path))
        self.assertEqual(renderer.defaultSize().width(), 16)
        image = QImage(16, 16, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        with QPainter(image) as painter:
            renderer.render(painter)
        self.assertEqual(image.pixelColor(1, 2).name(), "#dfdfdf")
        self.assertEqual(image.pixelColor(8, 13).alpha(), 0)
        w.tabs.setCurrentIndex(1)
        self.assertEqual(w.installed.count(), 1)
        self.assertEqual(w.saved_icons[path.stem][0], self.places / path.name)

    def test_match_emblem_colour_repairs_selected_legacy_icons_without_moving_them(self):
        from papirus_folder_extras import artwork

        (self.theme / ".papirus-folder-extras.json").write_text('{"ink":"#302713"}')
        mark = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
                '<g fill="#ffffff"><path d="M22 27h4v4h-4Z"/></g>'
                '<path fill="none" stroke="#ffffff" stroke-width="2" d="M20 24h8"/></svg>')
        for name in ("a", "b", "c"):
            (self.places / f"folder-{name}.svg").write_text(
                artwork.render(BASE, mark, "#ffffff", False, placement=(100, 5, 0, 0)))
        w = self.window
        w.tabs.setCurrentIndex(1)
        w.installed.selectAll()
        w.installed.item(2).setSelected(False)
        w.match_ink.click()
        for name, ink in (("a", "#302713"), ("b", "#302713"), ("c", "#ffffff")):
            renderer = QSvgRenderer(str(self.places / f"folder-{name}.svg"))
            self.assertEqual(self.pixel(renderer, 29, 29), ink)
            self.assertEqual(self.pixel(renderer, 29, 24), ink)
            self.assertEqual(self.pixel(renderer, 24, 29), "#5294e2")

    def test_add_missing_small_icons_from_installed_selection_without_the_original_catalogue(self):
        legacy = BASE.replace("<path ", "<!-- Papirus Folder Extras | managed --><path ").replace(
            "</svg>", '<g transform="scale(1)" color="#ffffff"><path d="M15 20h18v18H15Z"/></g></svg>')
        for name in ("a", "b", "c"):
            (self.places / f"folder-{name}.svg").write_text(legacy)
        w = self.window
        w.tabs.setCurrentIndex(1)
        w.installed.selectAll()
        w.installed.item(2).setSelected(False)
        w.add_small.click()
        small = self.theme / "16x16/places"
        self.assertEqual(sorted(p.name for p in small.glob("*.svg")), ["folder-a.svg", "folder-b.svg"])
        self.assertTrue(QSvgRenderer(str(small / "folder-a.svg")).isValid())
        self.assertEqual((self.places / "folder-a.svg").read_text(), legacy)
        self.assertEqual(w.installed.count(), 3)
        w.add_small.click()
        self.assertIn("0", w.installed_count.text())

    def test_installed_duplicate_rename_and_confirm_multi_remove(self):
        from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox

        w = self.window
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        w.offset_x.setValue(5)
        w.install_button.click()
        self.wait_for_job()
        original = self.places / "folder-extra-another.svg"
        before = original.read_bytes()
        w.tabs.setCurrentIndex(1)

        def duplicate(dialog):
            dialog.name.setText("My Copy")
            dialog.placement.offset_x.setValue(-6)
            dialog.colour_fields[0].setText("#ac1155")
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, "exec", duplicate):
            w.duplicate_icon.click()
        self.assertEqual(w.installed.currentItem().text(), "folder-my-copy")
        copied = self.places / "folder-my-copy.svg"
        small = self.theme / "16x16/places"
        self.assertTrue((small / copied.name).is_file())
        self.assertEqual(self.pixel(QSvgRenderer(str(copied)), 35, 29), "#ac1155")
        self.assertEqual(self.pixel(QSvgRenderer(str(copied)), 13, 29), "#1d344f")
        with patch.object(QInputDialog, "getText", return_value=("New Name", True)):
            w.rename_icon.click()
        self.assertFalse(copied.exists())
        self.assertFalse((small / copied.name).exists())
        self.assertTrue((small / "folder-new-name.svg").is_file())
        self.assertEqual(w.installed.currentItem().text(), "folder-new-name")
        self.assertEqual(original.read_bytes(), before)
        w.installed.selectAll()
        self.assertFalse(w.edit_icon.isEnabled())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            w.remove_icons.click()
        self.assertEqual(w.installed.count(), 2)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.remove_icons.click()
        self.assertEqual(w.installed.count(), 0)
        self.assertFalse(original.exists())
        self.assertEqual(list(small.glob("*.svg")), [])
        self.assertFalse(w.remove_icons.isEnabled())

    def test_installed_cancel_and_filtered_remove_leave_hidden_icons_untouched(self):
        from PySide6.QtWidgets import QDialog, QMessageBox

        w = self.window
        w.select_all.click()
        w.install_button.click()
        self.wait_for_job()
        paths = sorted(self.places.glob("folder-*.svg"))
        self.assertEqual(len(paths), 3)
        originals = {p: p.read_bytes() for p in paths}
        w.tabs.setCurrentIndex(1)

        def cancel(dialog):
            dialog.placement.zoom.setValue(200)
            return QDialog.DialogCode.Rejected

        with patch.object(QDialog, "exec", cancel):
            w.edit_icon.click()
        self.assertEqual({p: p.read_bytes() for p in paths}, originals)
        w.installed_grid.selectAll()
        w.installed_search.setText("another")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.remove_icons.click()
        self.assertFalse(paths[0].exists())
        for path in paths[1:]:
            self.assertEqual(path.read_bytes(), originals[path])

    def test_apply_to_folder_picker_keeps_dolphin_settings_and_handles_cancellation(self):
        w = self.window
        self.assertFalse(w.apply_folder.isVisible())
        w.tabs.setCurrentIndex(1)
        self.assertFalse(w.apply_folder.isEnabled())
        w.tabs.setCurrentIndex(0)
        w.select_all.click()
        w.install_button.click()
        self.wait_for_job()
        w.tabs.setCurrentIndex(1)
        w.installed.selectAll()
        self.assertFalse(w.apply_folder.isEnabled())
        w.installed.setCurrentRow(1)
        self.assertTrue(w.apply_folder.isEnabled())
        folder = self.root / "My Projects"
        folder.mkdir()
        metadata = folder / ".directory"
        original = b"# keep\r\n[Desktop Entry]\r\nIcon=old\r\nName=Work\r\n\r\n[Dolphin]\r\nIcon=other\r\nViewMode=1\r\n"
        metadata.write_bytes(original)
        with patch.object(QFileDialog, "getExistingDirectory", side_effect=["", str(folder)]):
            w.apply_folder.click()
            self.assertEqual(metadata.read_bytes(), original)
            w.apply_folder.click()
        self.assertEqual(metadata.read_bytes(), original.replace(b"Icon=old", b"Icon=folder-extra-example"))

    def test_drop_folder_on_installed_grid_list_and_single_uses_hovered_icon(self):
        w = self.window
        w.select_all.click()
        w.install_button.click()
        self.wait_for_job()
        w.tabs.setCurrentIndex(1)
        folder = self.root / "Drop Here"
        folder.mkdir()
        sentinel = folder / "original.txt"
        sentinel.write_text("untouched")
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(folder))])
        flags = (Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, data,
                 Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)

        def drop(view, pos, expected):
            enter = QDragEnterEvent(pos, *flags)
            QApplication.sendEvent(view, enter)
            self.assertTrue(enter.isAccepted())
            QApplication.sendEvent(view, QDragMoveEvent(pos, *flags))
            event = QDropEvent(QPointF(pos), *flags)
            QApplication.sendEvent(view, event)
            self.assertTrue(event.isAccepted())
            self.assertEqual(event.dropAction(), Qt.DropAction.CopyAction)
            self.assertEqual((folder / ".directory").read_text(), f"[Desktop Entry]\nIcon={expected}\n")
            self.assertEqual(sentinel.read_text(), "untouched")

        self.app.processEvents()
        grid = w.installed_grid
        drop(grid.viewport(), grid.visualRect(grid.model().index(1, 0)).center(), "folder-extra-example")
        drop(w.installed.viewport(), w.installed.visualItemRect(w.installed.item(2)).center(), "folder-extra-last_brand")
        w.installed.setCurrentRow(0)
        w.preview_mode.setCurrentIndex(1)
        drop(w.preview, w.preview.rect().center(), "folder-extra-another")

    def test_folder_drop_rejects_files_remote_urls_and_catalogue_previews(self):
        w = self.window
        w.select_all.click()
        w.install_button.click()
        self.wait_for_job()
        data = QMimeData()
        local = QUrl.fromLocalFile(str(self.root))
        for tab, urls in ((0, [local]), (1, [QUrl("sftp://example.org/folder")]),
                          (1, [QUrl.fromLocalFile(str(self.places / "folder.svg"))]), (1, [local, local])):
            w.tabs.setCurrentIndex(tab)
            w.preview_mode.setCurrentIndex(1)
            data.setUrls(urls)
            enter = QDragEnterEvent(w.preview.rect().center(), Qt.DropAction.CopyAction, data,
                                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(w.preview, enter)
            self.assertFalse(enter.isAccepted())
        self.assertFalse((self.root / ".directory").exists())

    def test_apply_context_menu_uses_exact_svg_from_other_theme(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QContextMenuEvent

        w = self.window
        other = self.root / "icons" / "Other"
        places = make_theme(other)
        w.target_theme.addItem("Other", other)
        w.target_theme.setCurrentText("Other")
        w.select_all.click()
        w.install_button.click()
        self.wait_for_job()
        w.tabs.setCurrentIndex(1)
        self.app.processEvents()
        view = w.installed_grid
        pos = view.visualRect(view.model().index(1, 0)).center()
        event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pos, view.viewport().mapToGlobal(pos))
        def choose():
            popup = QApplication.activePopupWidget()
            if popup:
                popup.actions()[0].trigger()
                popup.close()
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.root)):
            QTimer.singleShot(0, choose)
            QApplication.sendEvent(view.viewport(), event)
        icon = places / "folder-extra-example.svg"
        self.assertEqual((self.root / ".directory").read_text(), f"[Desktop Entry]\nIcon={icon}\n")

    def test_apply_rejects_an_icon_removed_while_the_picker_is_open(self):
        from PySide6.QtWidgets import QMessageBox

        w = self.window
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        w.install_button.click()
        self.wait_for_job()
        w.tabs.setCurrentIndex(1)

        def choose(*args):
            (self.places / "folder-extra-another.svg").unlink()
            return str(self.root)

        with patch.object(QFileDialog, "getExistingDirectory", choose), patch.object(QMessageBox, "warning") as warning:
            w.apply_folder.click()
            warning.assert_called_once()
        self.assertFalse((self.root / ".directory").exists())

    def test_workspace_aligns_catalogue_controls_and_palette_actions(self):
        w = self.window
        w.resize(980, 680)
        self.app.processEvents()
        self.assertEqual(w.browse.x(), w.variant.x())
        self.assertEqual(w.browse.width(), w.variant.width())
        self.assertEqual(w.preset.mapTo(w, w.preset.rect().topLeft()).x(),
                         w.install_button.mapTo(w, w.install_button.rect().topLeft()).x())
        self.assertEqual(w.clear.mapTo(w, w.clear.rect().bottomLeft()).y(),
                         w.install_button.mapTo(w, w.install_button.rect().bottomLeft()).y())

    def test_design_and_import_share_their_control_rows(self):
        w = self.window
        self.assertEqual([w.design.itemText(i) for i in range(w.design.count())],
                         ["Default", "Dark Paper", "Alternative", "Minimal"])
        w.base_theme.setCurrentIndex(0)
        self.assertEqual(w.base_theme.currentText(), "Desktop")
        self.assertEqual(w.base_theme.toolTip(), "Demo")
        w.resize(820, 600)
        w.source.setCurrentText("Search all")
        w.search.setText("example")
        w.iconify.search_finished.emit(w.search_token, ["test:example"], True, "")
        self.app.processEvents()
        self.assertGreaterEqual(w.import_button.width(), w.import_button.minimumSizeHint().width())

        def top(widget):
            return widget.mapTo(w, widget.rect().topLeft()).y()

        self.assertEqual(top(w.base_theme), top(w.design))
        self.assertEqual(top(w.design), top(w.preset))
        self.assertEqual(top(w.import_button), top(w.select_all))
        self.assertEqual(top(w.import_button), top(w.clear))
        self.assertTrue(w.more_results.isVisible())
        self.assertLess(top(w.more_results), top(w.import_button))
        w.resize(980, 680)
        self.app.processEvents()
        self.assertEqual(w.more_results.geometry().left(), w.import_button.geometry().left())
        self.assertEqual(w.more_results.width(), w.import_button.width())
        w.tabs.setCurrentIndex(1)
        self.assertFalse(w.import_button.isVisible())
        self.assertFalse(w.design.isVisible())

    def test_design_remembers_existing_mx_preference(self):
        from papirus_folder_extras.gui import FolderExtras

        settings = self.window.settings
        settings.setValue("design", "MX alternative")
        reopened = FolderExtras(settings)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.design.currentText(), "Alternative")
        reopened.design.setCurrentText("Default")
        reopened.close()
        self.assertEqual(settings.value("design"), "Papirus")

    def test_panel_borders_and_footers_align_in_both_views(self):
        w = self.window
        (self.places / "folder-test.svg").write_text(
            BASE.replace('<path ', '<!-- Papirus Folder Extras | managed --><path '))
        for width, height in ((980, 680), (780, 600)):
            w.resize(width, height)
            for tab, grid, expanded in ((0, False, False), (0, False, True), (0, True, False),
                                        (1, True, False), (1, False, False)):
                w.tabs.setCurrentIndex(tab)
                (w.preview_mode if tab else w.catalogue_mode).setCurrentIndex(0 if grid else 1)
                w.adjust.setChecked(expanded)
                self.app.processEvents()
                left, right = (w.splitter.widget(i) for i in (0, 1))
                # Compare the painted outer edges below the headers, including the rounded corners.
                start = w.tabs.mapTo(left, w.tabs.rect().bottomLeft()).y() + 1
                edges = []
                for pane in (left, right):
                    image = pane.grab().toImage()
                    x = round(2 * image.devicePixelRatio())
                    edges.append([image.pixelColor(x, y).rgba() for y in
                                  range(round(start * image.devicePixelRatio()), image.height())])
                self.assertGreater(len(set(edges[0])), 1)
                self.assertEqual(edges[0], edges[1], (width, tab, grid, expanded))
                count, target = (w.installed_count, w.target_theme) if tab else (w.count, w.target_label)
                self.assertEqual(count.mapTo(w, count.rect().center()).y(),
                                 target.mapTo(w, target.rect().center()).y())

    def test_grids_open_with_complete_rows_above_the_divider(self):
        w = self.window
        legacy = BASE.replace('<path ', '<!-- Papirus Folder Extras | managed --><path ')
        for i in range(40):
            (self.catalogue / f"brand-{i}.svg").write_text(ICON)
            (self.places / f"folder-{i}.svg").write_text(legacy)
        w.load_catalogue()
        w.catalogue_mode.setCurrentIndex(0)
        for tab, grid in enumerate((w.catalogue_grid, w.installed_grid)):
            w.tabs.setCurrentIndex(tab)
            self.app.processEvents()
            viewport = grid.viewport().rect()
            for row in range(grid.model().rowCount()):
                # Ignore the transparent padding around the icon and caption.
                tile = grid.visualRect(grid.model().index(row, 0)).adjusted(0, 4, 0, -4)
                if tile.intersects(viewport):
                    self.assertTrue(viewport.contains(tile), (tab, viewport, tile))

    def test_saved_theme_retains_installed_emblems_and_updates_selected_placement(self):
        w = self.window
        for row in (0, 1):
            w.icons.item(row).setCheckState(Qt.CheckState.Checked)
        w.install_button.click()
        self.wait_for_job()
        w.icons.item(1).setCheckState(Qt.CheckState.Unchecked)
        w.adjust.click()
        w.offset_x.setValue(8)
        w.preset.setCurrentText("Forest Green")
        self.save_theme(w, "Wood")
        self.wait_for_job()
        w.target_theme.setCurrentText("Papirus Wood")
        self.assertEqual(w.target_theme.currentText(), "Papirus Wood", w.status.text())
        w.tabs.setCurrentIndex(1)
        self.assertEqual(w.installed.count(), 2)
        w.installed_search.setText("another")
        self.assertEqual(self.pixel(w.preview.renderer(), 17, 29), "#41785b")
        self.assertEqual(self.pixel(w.preview.renderer(), 38, 29), "#ffffff")

    def test_reopening_installed_after_browsing_and_filtering(self):
        w = self.window
        legacy = BASE.replace('<path ', '<!-- Papirus Folder Extras | managed --><path ')
        for index in range(60):
            (self.places / f"folder-{index}.svg").write_text(legacy)
        for _ in range(10):
            w.tabs.setCurrentIndex(1)
            for row in range(60):
                w.installed.setCurrentRow(row)
            w.installed_search.setText("missing")
            w.installed_search.clear()
            self.assertTrue(w.preview.renderer().isValid())
            w.tabs.setCurrentIndex(0)
            self.app.processEvents()

    def test_logo_catalogues_filter_variants_and_install_original_colours(self):
        data = self.catalogue.parent.parent
        for name, subdir, slug, prefix in (
            ("Lobe Icons", "lobe-icons/icons", "cloud-", "lobe"),
            ("theSVG", "thesvg/public/icons/cloud", "", "thesvg"),
        ):
            with self.subTest(name=name):
                directory = data / subdir
                directory.mkdir(parents=True)
                for variant in ("dark", "light", "color"):
                    (directory / f"{slug}{variant}.svg").write_text(
                        ICON.replace("<path ", '<path fill="#fa8031" '))
                self.window.source.setCurrentText(name)
                self.assertEqual(self.window.icons.count(), 3)
                for variant in ("Dark", "Light", "Color"):
                    self.window.variant.setCurrentText(variant)
                    visible = [i for i in self.window.items() if not i.isHidden()]
                    self.assertEqual(len(visible), 1)
                    self.assertIn(variant.lower(), visible[0].text().lower())
                self.window.select_all.click()
                self.window.install_button.click()
                self.wait_for_job()
                paths = list(self.places.glob(f"folder-extra-{prefix}-*.svg"))
                self.assertEqual([p.name for p in paths], [f"folder-extra-{prefix}-cloud-color.svg"])
                self.assertIn("#fa8031", paths[0].read_text())
                self.window.variant.setCurrentIndex(0)

    def test_dashboard_and_iconify_emblems_paint_in_preview_and_installed_svg(self):
        data = self.catalogue.parent.parent
        dashboard = data / "dashboard-icons" / "svg"
        dashboard.mkdir(parents=True)
        (dashboard / "service.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 4 40 20">'
            '<svg x="10" y="6" width="16" height="16" viewBox="0 0 8 8">'
            '<path fill="#e04030" d="M0 0h8v8H0Z"/></svg></svg>'
        )
        iconify = data / "iconify" / "lucide"
        iconify.mkdir(parents=True)
        (iconify / "icons.json").write_text(
            '{"prefix":"lucide","width":32,"height":16,"icons":'
            '{"gauge":{"body":"<path fill=\\"currentColor\\" d=\\"M0 0h32v16H0Z\\"/>"}}}'
        )
        for catalogue, slug, ink in (
            ("Dashboard Icons", "dashboard-service", "#e04030"),
            ("Iconify · Lucide", "iconify-lucide-gauge", "#1d344f"),
        ):
            with self.subTest(catalogue=catalogue):
                self.window.source.setCurrentText(catalogue)
                self.window.icons.item(0).setCheckState(Qt.CheckState.Checked)
                self.window.install_button.click()
                self.wait_for_job()
                svg = self.places / f"folder-extra-{slug}.svg"
                for renderer in (self.window.preview.renderer(), QSvgRenderer(str(svg))):
                    image = QImage(48, 48, QImage.Format.Format_ARGB32)
                    image.fill(Qt.GlobalColor.transparent)
                    painter = QPainter(image)
                    renderer.render(painter)
                    painter.end()
                    self.assertEqual(image.pixelColor(24, 29).name(), ink)

    def test_checked_icons_install_to_active_theme_without_a_folder_dialog(self):
        (self.theme / "index.theme").write_text(
            "[Icon Theme]\nName=Demo\nDirectories=48x48/places,scalable/places\n"
            "ScaledDirectories=48x48@2x/places\n"
            "[48x48/places]\nSize=48\n[48x48@2x/places]\nSize=48\nScale=2\n"
            "[scalable/places]\nSize=48\nType=Scalable\n"
        )
        self.window.source.setCurrentText("Simple Icons")
        self.window.search.setText("Example Brand")
        first = self.window.icons.item(1)
        self.assertEqual(first.text(), "Example Brand")
        self.assertFalse(first.isHidden())
        self.assertTrue(self.window.icons.item(0).isHidden())
        self.window.icons.setCurrentItem(first)
        first.setCheckState(Qt.CheckState.Checked)
        self.assertTrue(self.window.preview.renderer().isValid())
        self.window.search.setText("Another Brand")
        second = self.window.icons.item(0)
        second.setCheckState(Qt.CheckState.Checked)
        self.assertTrue(first.isHidden())
        self.assertTrue(self.window.save_theme_button.isVisible())
        self.assertEqual(self.window.install_button.text(), "Add Icons")
        with patch.object(QFileDialog, "getExistingDirectory") as get_directory:
            self.window.install_button.click()
            get_directory.assert_not_called()
        self.wait_for_job()
        for size in ("48x48", "48x48@2x", "scalable"):
            files = sorted((self.theme / size / "places").glob("folder-extra-*.svg"))
            self.assertEqual([f.name for f in files], ["folder-extra-another.svg", "folder-extra-example.svg"])
            root = ET.parse(files[0]).getroot()
            self.assertIn("fill:#5294e2", [shape.get("style") for shape in root])

    def test_monochrome_is_per_coloured_emblem_in_preview_grid_and_install(self):
        w = self.window
        self.assertFalse(w.monochrome.isVisible())
        directory = self.catalogue.parent.parent / "lobe-icons/icons"
        directory.mkdir(parents=True)
        for slug, paint in (("alpha", "#f80"), ("beta", "#35ab61"), ("grey", "#888888")):
            (directory / f"{slug}.svg").write_text(ICON.replace("<path ", f'<path fill="{paint}" '))
        w.source.setCurrentText("Lobe Icons")
        self.assertTrue(w.monochrome.isVisible())
        self.assertFalse(w.monochrome.isChecked())
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#ff8800")
        w.catalogue_mode.setCurrentIndex(0)
        QTest.qWait(40)
        before = w.catalogue_grid.viewport().grab().toImage()
        w.catalogue_mode.setCurrentIndex(1)
        w.monochrome.click()
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#1d344f")
        w.catalogue_mode.setCurrentIndex(0)
        QTest.qWait(40)
        self.assertNotEqual(w.catalogue_grid.viewport().grab().toImage(), before)
        w.catalogue_mode.setCurrentIndex(1)
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        w.icons.setCurrentRow(1)
        w.icons.item(1).setCheckState(Qt.CheckState.Checked)
        self.assertFalse(w.monochrome.isChecked())
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#35ab61")
        w.icons.setCurrentRow(2)
        self.assertFalse(w.monochrome.isVisible())
        w.icons.setCurrentRow(0)
        self.assertTrue(w.monochrome.isChecked())
        w.monochrome.click()
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#ff8800")
        w.monochrome.click()
        w.preset.setCurrentText("Fedora Blue")
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#ffffff")
        w.install_button.click()
        self.wait_for_job()
        for slug, paint in (("alpha", "#ffffff"), ("beta", "#35ab61")):
            saved = self.places / f"folder-extra-lobe-{slug}.svg"
            self.assertEqual(self.pixel(QSvgRenderer(str(saved)), 24, 29), paint)
        w.tabs.setCurrentIndex(1)
        self.assertFalse(w.monochrome.isVisible())

    def test_monochrome_removes_colour_filters_from_online_emblems(self):
        w = self.window
        path = w.iconify.icon_path("brand:filtered")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18">'
            '<filter id="red"><feColorMatrix values="0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 0 0 1 0"/></filter>'
            '<path fill="#30b" filter="url(#red)" d="M0 0h18v18H0Z"/></svg>'
        )
        w.source.setCurrentText("Iconify · Search all")
        w.search.setText("filtered")
        w.iconify.search_finished.emit(w.search_token, ["brand:filtered"], False, "")
        self.assertTrue(w.monochrome.isVisible())
        w.monochrome.click()
        self.assertEqual(self.pixel(w.preview.renderer(), 24, 29), "#1d344f")

    def test_monochrome_import_preserves_holes_gradients_and_strokes(self):
        source = self.root / "Artwork.svg"
        original = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18">'
            '<defs><linearGradient id="g"><stop stop-color="red"/>'
            '<stop offset="1" style="stop-color:#0077ff"/></linearGradient></defs>'
            '<path fill="url(#g)" d="M0 0h8v18H0Z"/>'
            '<rect x="10" y="2" width="7" height="14" style="fill:none;stroke:#0f0;stroke-width:2"/>'
            '<path d="M12 3h3v3h-3Z"/></svg>'
        )
        source.write_text(original)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "SVG (*.svg)")):
            self.window.import_button.click()
        self.assertTrue(self.window.monochrome.isVisible())
        self.window.monochrome.click()
        self.window.install_button.click()
        self.wait_for_job()
        installed = self.places / "folder-extra-custom-artwork.svg"
        for renderer in (self.window.preview.renderer(), QSvgRenderer(str(installed))):
            for x, y in ((18, 29), (25, 29), (28, 24)):
                self.assertEqual(self.pixel(renderer, x, y), "#1d344f")
            self.assertEqual(self.pixel(renderer, 28, 29), "#5294e2")
        self.assertEqual(source.read_text(), original)

    def test_imported_svg_is_centred_scaled_and_installed(self):
        source = self.root / "My Badge.svg"
        source.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="10 20 80 40">'
            '<path fill="#d35f47" d="M10 20h80v40H10Z"/></svg>'
        )
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(source), "SVG (*.svg)")):
            self.window.import_button.click()
        self.assertEqual(self.window.source.currentText(), "My SVGs")
        self.assertEqual(self.window.icons.currentItem().checkState(), Qt.CheckState.Checked)
        self.window.install_button.click()
        self.wait_for_job()
        installed = self.places / "folder-extra-custom-my-badge.svg"
        for renderer in (self.window.preview.renderer(), QSvgRenderer(str(installed))):
            image = QImage(48, 48, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            renderer.render(painter)
            painter.end()
            self.assertEqual(image.pixelColor(24, 29).name(), "#d35f47")
            self.assertEqual(image.pixelColor(10, 29).name(), "#5294e2")
            self.assertEqual(image.pixelColor(24, 37).name(), "#5294e2")

    def test_filtered_logo_selection_only_installs_the_visible_results(self):
        directory = self.catalogue.parent.parent / "lobe-icons/packages/static-svg/icons"
        directory.mkdir(parents=True)
        for slug in ("alpha", "beta"):
            (directory / f"{slug}.svg").write_text(ICON)
        self.window.source.setCurrentText("Lobe Icons")
        self.window.search.setText("alpha")
        self.window.select_all.click()
        self.window.install_button.click()
        self.wait_for_job()
        self.assertEqual([p.stem for p in self.places.glob("folder-extra-*")], ["folder-extra-lobe-alpha"])

    def test_color_includes_coloured_defaults_and_excludes_named_dark_and_mono(self):
        directory = self.catalogue.parent.parent / "thesvg/public/icons/python"
        directory.mkdir(parents=True)
        for variant, paint in (("default", "#3078c0"), ("dark", "#3078c0"), ("mono", "#ffffff")):
            (directory / f"{variant}.svg").write_text(ICON.replace("<path ", f'<path fill="{paint}" '))
        self.window.source.setCurrentText("theSVG")
        self.window.variant.setCurrentText("Color")
        self.assertEqual([i.text() for i in self.window.items() if not i.isHidden()], ["python"])

    def test_search_all_avoids_duplicate_download_of_a_local_iconify_hit(self):
        directory = self.catalogue.parent.parent / "iconify/lucide"
        directory.mkdir(parents=True)
        (directory / "icons.json").write_text(json.dumps({"prefix": "lucide",
            "icons": {"server": {"body": '<path d="M0 0h16v16H0Z"/>'}}}))
        window = self.window
        window.source.setCurrentText("Search all")
        window.search.setText("server")
        window.iconify.search_finished.emit(window.search_token, ["lucide:server"], False, "")
        hits = [i.text() for i in window.items() if "server" in i.text().lower() and "Iconify" in i.text()]
        self.assertEqual(hits, ["server · Iconify · Lucide"])

    def test_search_all_keeps_same_name_from_different_sources_across_queries(self):
        data = self.catalogue.parent.parent
        for file in ("lobe-icons/icons/example.svg", "thesvg/public/icons/example/default.svg",
                     "dashboard-icons/svg/example-light.svg", "iconify/downloads/brand:example.svg"):
            path = data / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(ICON)
        window = self.window
        window.source.setCurrentText("Search all")
        window.search.setText("example")
        window.iconify.search_finished.emit(window.search_token, ["brand:example"], False, "")
        visible = [i for i in window.items() if not i.isHidden()]
        self.assertEqual(len(visible), 5)
        self.assertTrue(any("Lobe Icons" in i.text() for i in visible))
        window.select_all.click()
        token = window.search_token
        window.search.setText("another")
        window.iconify.search_finished.emit(token, ["late:example"], False, "")
        window.iconify.search_finished.emit(window.search_token, [], False, "offline")
        self.assertEqual([i.text() for i in window.items() if not i.isHidden()], ["Another Brand · Simple Icons"])
        window.select_all.click()
        window.install_button.click()
        self.wait_for_job()
        self.assertEqual({p.stem for p in self.places.glob("folder-extra-*")}, {
            "folder-extra-lobe-example", "folder-extra-thesvg-example", "folder-extra-example",
            "folder-extra-dashboard-example-light", "folder-extra-iconify-brand-example", "folder-extra-another"
        }, window.status.text())

    def test_selections_from_different_iconify_searches_install_together(self):
        from papirus_folder_extras import gui

        class IconifyFixture(BaseHTTPRequestHandler):
            def do_GET(self):
                request = urlsplit(self.path)
                if request.path == "/search":
                    query = parse_qs(request.query)["query"][0]
                    items = {"server": ["tabler:server"], "rabbit": ["ph:rabbit"]}[query]
                    data = json.dumps({"icons": items + ["palette:logo"], "total": len(items) + 1,
                                       "collections": {"palette": {"palette": True}}, "limit": 64}).encode()
                else:
                    data = ICON.replace("<path ", '<path fill="currentColor" ').encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), IconifyFixture) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.object(gui, "ICONIFY_API", f"http://127.0.0.1:{server.server_port}", create=True):
                    settings = QSettings(str(self.root / "online.ini"), QSettings.Format.IniFormat)
                    window = gui.FolderExtras(settings)
                self.addCleanup(window.close)
                window.show()
                window.source.setCurrentText("Iconify · Search all")
                for query, name in (("server", "tabler:server"), ("rabbit", "ph:rabbit")):
                    window.search.setText(query)
                    for _ in range(150):
                        item = window.icons.item(0)
                        if item and item.text() == name:
                            break
                        QTest.qWait(20)
                    else:
                        self.fail(window.status.text())
                    item.setCheckState(Qt.CheckState.Checked)
                window.install_button.click()
                for _ in range(150):
                    if window.install_button.isEnabled():
                        break
                    QTest.qWait(20)
                self.assertEqual(
                    {path.name for path in self.places.glob("folder-extra-iconify-*.svg")},
                    {"folder-extra-iconify-tabler-server.svg", "folder-extra-iconify-ph-rabbit.svg"},
                    window.status.text(),
                )
                window.variant.setCurrentText("Color")
                for _ in range(100):
                    if window.icons.count():
                        break
                    QTest.qWait(10)
                self.assertEqual([item.text() for item in window.items()], ["palette:logo"])
            finally:
                server.shutdown()
                thread.join()

    def test_builtin_designs_preview_install_and_reopen_without_mx(self):
        from papirus_folder_extras.gui import FolderExtras

        def pixels(renderer):
            image = QImage(48, 48, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            with QPainter(image) as painter:
                renderer.render(painter)
            return image

        with patch.dict(os.environ, {"XDG_DATA_DIRS": str(self.root)}):
            w = FolderExtras(self.window.settings)
        self.addCleanup(w.close)
        w.show()
        w.icons.item(0).setCheckState(Qt.CheckState.Checked)
        for design in ("Default", "Dark Paper", "Alternative", "Minimal"):
            with self.subTest(design=design):
                w.base_theme.setCurrentText("Demo")
                w.design.setCurrentText(design)
                self.assertTrue(w.install_button.isEnabled(), w.status.text())
                preview = pixels(w.preview.renderer())
                self.assertEqual(preview.pixelColor(7, 23).name(), "#5294e2")
                centre = (33, 31) if design == "Alternative" else (24, 29)
                self.assertEqual(preview.pixelColor(*centre).name(), "#1d344f")
                if design in ("Default", "Dark Paper"):
                    self.assertEqual(preview.pixelColor(12, 14).name(),
                                     "#2c2c2c" if design == "Dark Paper" else "#e4e4e4")
                if design == "Alternative":
                    self.assertEqual(preview.pixelColor(10, 15).name(), "#5294e2")
                if design == "Minimal":
                    self.assertEqual(preview.pixelColor(14, 27).name(), "#1d344f")
                w.install_button.click()
                self.assertTrue(w.process.waitForFinished(3000), w.status.text())
                installed = self.places / "folder-extra-another.svg"
                self.assertEqual(pixels(QSvgRenderer(str(installed))), preview, w.status.text())
                if design == "Default":
                    continue
                self.save_theme(w, design)
                self.assertTrue(w.process.waitForFinished(3000), w.status.text())
                w.base_theme.setCurrentText("Papirus " + design)
                self.assertEqual(w.base_theme.currentText(), "Papirus " + design, w.status.text())
                self.assertEqual(w.design.currentText(), design)
                self.assertEqual(pixels(w.preview.renderer()), preview)
        self.assertEqual((self.places / "folder.svg").read_text(), BASE)

    def test_removed_design_prefs_use_base_theme_without_changing_existing_icons(self):
        from papirus_folder_extras.gui import FolderExtras

        settings = self.window.settings
        for old_design in ("inset", "badge"):
            with self.subTest(design=old_design):
                settings.setValue("design", old_design)
                saved = BASE.replace("<path ", "<!-- Papirus Folder Extras | managed --><path ")
                saved = saved.replace("<svg ", f'<svg data-pfe-design="{old_design}" ')
                existing = self.places / "folder-test.svg"
                existing.write_text(saved)
                w = FolderExtras(settings)
                self.addCleanup(w.close)
                self.assertEqual(w.design.currentText(), "Default")
                w.tabs.setCurrentIndex(1)
                self.assertEqual(w.installed.item(0).text(), "folder-test")
                self.assertEqual(existing.read_text(), saved)
                w.close()

    def test_mx_design_moves_emblem_and_saves_recolourable_folded_folders(self):
        from papirus_folder_extras.gui import FolderExtras

        mx = self.root / "icons" / "Papirus-MX"
        places = make_theme(mx)
        folded = ('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48"><g>'
                  '<path fill="#86460b" d="M4 6H22L26 10H44V36H4Z"/>'
                  '<path fill="#6ba4e7" d="M4 14H22L26 10H44V42H4Z"/>'
                  '<path fill="#ffffff" opacity=".1" d="M4 14H22V15H4Z"/></g></svg>')
        (places / "folder.svg").write_text(folded)
        (places / "folder-music.svg").write_text(folded.replace(
            "</svg>", '<path fill="#ffffff" d="M26 24H40V38H26Z"/></svg>'))
        (self.places / "folder-music.svg").write_text(BASE.replace(
            "</svg>", '<path style="fill:#1d344f" d="M15 20H33V38H15Z"/></svg>'))
        with patch.dict(os.environ, {"XDG_DATA_DIRS": str(self.root)}):
            window = FolderExtras(self.window.settings)
        self.addCleanup(window.close)
        window.show()
        window.design.setCurrentText("Alternative")
        self.assertTrue(window.save_theme_button.isVisible())
        window.icons.item(0).setCheckState(Qt.CheckState.Checked)
        window.install_button.click()
        for _ in range(150):
            if not window.busy:
                break
            QTest.qWait(20)
        installed = self.places / "folder-extra-another.svg"
        self.assertTrue(installed.exists(), window.status.text())
        for renderer in (window.preview.renderer(), QSvgRenderer(str(installed))):
            image = QImage(48, 48, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            renderer.render(painter)
            painter.end()
            self.assertEqual(image.pixelColor(10, 15).name(), "#5294e2")
            self.assertEqual(image.pixelColor(20, 29).name(), "#5294e2")
            self.assertEqual(image.pixelColor(37, 34).name(), "#1d344f")
        self.save_theme(window, "Fold")
        for _ in range(150):
            if not window.busy:
                break
            QTest.qWait(20)
        saved = self.root / "icons/Papirus Fold/48x48/places"
        self.assertTrue(saved.exists(), window.status.text())
        self.assertIn("Inherits=breeze-dark,hicolor", (saved.parents[1] / "index.theme").read_text())
        self.assertIn("#5294e2", (saved / "folder.svg").read_text())
        self.assertIn("#1d344f", (saved / "folder-music.svg").read_text())
        self.assertIn("#ffffff", (saved / "folder-music.svg").read_text())
        music = QImage(48, 48, QImage.Format.Format_ARGB32)
        with QPainter(music) as painter:
            QSvgRenderer(str(saved / "folder-music.svg")).render(painter)
        self.assertEqual(music.pixelColor(20, 29).name(), "#5294e2")
        self.assertEqual(music.pixelColor(37, 34).name(), "#1d344f")
        window.base_theme.setCurrentText("Papirus-MX")
        self.assertEqual(window.design.currentText(), "Alternative")
        self.assertEqual(window.colour_fields[0][0].text(), "#6ba4e7")
        window.preset.setCurrentText("KDE accent")
        for design in ("Default", "Minimal"):
            window.design.setCurrentText(design)
            self.assertTrue(window.folder_name.isVisible(), window.preview_name.text())
        window.preset.setCurrentText("Theme colours")
        window.base_theme.setCurrentText("Papirus Fold")
        self.assertEqual(window.colour_fields[0][0].text(), "#5294e2")
        window.design.setCurrentText("Default")
        self.assertEqual(window.design.currentIndex(), 0)
        self.assertTrue(window.preview.renderer().isValid())
        self.assertEqual((self.places / "folder.svg").read_text(), BASE)

    def test_save_without_edits_or_selection_uses_light_and_keeps_spaces(self):
        w = self.window
        self.assertTrue(w.save_theme_button.isVisible())
        self.save_theme(w, "Papirus  Café Gold", "Light")
        self.assertTrue(w.process.waitForFinished(3000), w.status.text())
        theme = self.root / "icons/Papirus Café Gold"
        text = (theme / "index.theme").read_text()
        self.assertIn("Name=Papirus Café Gold", text)
        self.assertIn("Inherits=breeze,hicolor", text)
        self.assertTrue((theme / "48x48/apps/editor.svg").is_file())
        self.assertEqual((self.root / "kdeglobals").read_text(), "[Icons]\nTheme=Demo\n")

    def test_select_all_installs_to_user_theme_even_with_a_filter(self):
        other = self.root / "icons" / "Other"
        other_places = make_theme(other)
        self.window.close()
        from papirus_folder_extras.gui import FolderExtras

        self.window = FolderExtras(self.window.settings)
        self.addCleanup(self.window.close)
        self.window.show()
        self.window.source.setCurrentText("Simple Icons")
        self.window.search.setText("Last")
        self.window.select_all.click()
        self.window.target_theme.setCurrentText("Other")
        self.assertEqual(self.window.install_button.text(), "Add Icons")
        self.window.install_button.click()
        self.wait_for_job()
        self.assertEqual(len(list(other_places.glob("folder-extra-*.svg"))), 3)
        self.assertTrue((other_places / "folder-extra-last_brand.svg").is_file())
        self.assertEqual((other_places / "folder.svg").read_text(), BASE)
        self.assertEqual(list(self.places.glob("folder-extra-*.svg")), [])

    def test_editing_theme_face_updates_preview_and_survives_restart(self):
        self.window.source.setCurrentText("Simple Icons")
        face, _ = self.window.colour_fields[0]
        self.assertEqual(face.text(), "#5294e2")
        face.selectAll()
        QTest.keyClicks(face, "#ff3300")
        self.assertEqual(self.window.preset.currentText(), "Custom")
        image = QImage(48, 48, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        self.window.preview.renderer().render(painter)
        painter.end()
        self.assertEqual(image.pixelColor(8, 35).name(), "#ff3300")
        settings = self.window.settings
        self.window.close()
        from papirus_folder_extras.gui import FolderExtras
        reopened = FolderExtras(settings)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.preset.currentText(), "Custom")
        self.assertEqual(reopened.colour_fields[0][0].text(), "#ff3300")

    def test_grid_follows_desktop_when_file_watches_are_exhausted(self):
        from papirus_folder_extras.gui import FolderExtras, QFileSystemWatcher
        with patch.object(QFileSystemWatcher, "addPath", return_value=False):
            settings = QSettings(str(self.root / "unwatched.ini"), QSettings.Format.IniFormat)
            w = FolderExtras(settings)
            self.addCleanup(w.close)
            w.show()
            w.catalogue_mode.setCurrentIndex(0)
            w.preset.setCurrentText("KDE accent")
            QTest.qWait(50)
            preview = w.catalogue_grid.viewport().grab().toImage()
            (self.root / "kdeglobals").write_text("[General]\nAccentColor=18,103,84\n[Icons]\nTheme=Demo\n")
            for _ in range(70):
                QTest.qWait(20)
                if w.accent_colour == "#126754":
                    break
            self.assertEqual(w.accent_colour, "#126754")
            self.assertNotEqual(w.catalogue_grid.viewport().grab().toImage(), preview)

    def test_desktop_preview_follows_kde_theme(self):
        previous = self.root / "icons" / "Previous"
        previous_places = make_theme(previous)
        (previous_places / "folder.svg").write_text(BASE.replace("#5294e2", "#126754"))
        kdeglobals = self.root / "kdeglobals"
        kdeglobals.write_text("[General]\nAccentColor=104,107,111\n[Icons]\nTheme=Previous\n")
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.root)}):
            from papirus_folder_extras.gui import FolderExtras

            settings = QSettings(str(self.root / "desktop-test.ini"), QSettings.Format.IniFormat)
            window = FolderExtras(settings)
            self.addCleanup(window.close)
            window.show()
            self.assertEqual(window.colour_fields[0][0].text(), "#126754")
            self.assertEqual(window.target_theme.currentData(), previous)
            kdeglobals.write_text("[Icons]\nTheme=Demo\n")
            for _ in range(50):
                if window.colour_fields[0][0].text() == "#5294e2":
                    break
                QTest.qWait(20)
            self.assertEqual(window.colour_fields[0][0].text(), "#5294e2")
            self.assertEqual(window.target_theme.currentData(), self.theme)

    def test_desktop_accent_is_rendered_in_preview(self):
        (self.root / "kdeglobals").write_text("[General]\nAccentColor=104,107,111\n[Icons]\nTheme=Demo\n")
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.root)}):
            from papirus_folder_extras.gui import FolderExtras

            settings = QSettings(str(self.root / "accent-test.ini"), QSettings.Format.IniFormat)
            window = FolderExtras(settings)
            self.addCleanup(window.close)
            window.source.setCurrentText("Simple Icons")
            window.preset.setCurrentText("KDE accent")
            image = QImage(48, 48, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            window.preview.renderer().render(painter)
            painter.end()
            self.assertEqual(image.pixelColor(8, 35).name(), "#686b6f")

    def test_workspace_follows_live_kde_colour_scheme(self):
        kdeglobals = self.root / "kdeglobals"
        for surface, foreground, expected in (
            ("244,245,247", "30,33,39", "#f4f5f7"),
            ("26,28,34", "237,239,245", "#1a1c22"),
        ):
            kdeglobals.write_text(
                f"[Icons]\nTheme=Demo\n[Colors:Window]\nBackgroundNormal={surface}\n"
                f"ForegroundNormal={foreground}\n"
            )
            for _ in range(50):
                colour = self.window.grab().toImage().pixelColor(2, 2).name()
                if colour == expected:
                    break
                QTest.qWait(20)
            self.assertEqual(colour, expected)

    def test_theme_colours_use_stock_emblem_ink(self):
        for ink in ("#1d344f", "#ffffff"):
            with self.subTest(ink=ink):
                name = f"Theme-{ink[1:]}"
                theme = self.root / "icons" / name
                places = make_theme(theme)
                (places / "folder-documents.svg").write_text(BASE.replace(
                    "</svg>", f'<path style="fill:{ink}" d="M20 20h10v10H20Z"/></svg>'
                ))
                from papirus_folder_extras.gui import FolderExtras

                settings = QSettings(str(self.root / f"{name}.ini"), QSettings.Format.IniFormat)
                window = FolderExtras(settings)
                self.addCleanup(window.close)
                window.source.setCurrentText("Simple Icons")
                window.base_theme.setCurrentText(name)
                self.assertEqual(window.colour_fields[2][0].text(), ink)

    def test_save_named_theme_installs_stock_and_selected_icons(self):
        self.window.source.setCurrentText("Simple Icons")
        self.window.icons.item(0).setCheckState(Qt.CheckState.Checked)
        self.window.preset.setCurrentText("Fedora Blue")
        self.save_theme(self.window, "Night Test")
        self.wait_for_job()
        theme = self.root / "icons" / "Papirus Night Test"
        index = (theme / "index.theme").read_text()
        self.assertIn("Name=Papirus Night Test", index)
        self.assertIn("Inherits=breeze-dark,hicolor", index)
        self.assertIn("48x48/places", index)
        self.assertTrue((theme / "48x48/places/folder-extra-another.svg").is_file())
        self.assertIn("fill:#007fff", (theme / "48x48/places/folder.svg").read_text())
        self.assertEqual((self.places / "folder.svg").read_text(), BASE)
        self.assertGreaterEqual(self.window.target_theme.findText("Papirus Night Test"), 0)

    def test_system_tray_and_theme_tools_route_to_selected_theme(self):
        from papirus_folder_extras import overrides, tray

        w = self.window
        self.assertEqual([w.tabs.tabText(i) for i in range(w.tabs.count())],
                         ["Catalogue", "Installed", "System", "Tray", "Themes"])
        w.tabs.setCurrentIndex(2)
        tools = w.tools
        self.assertEqual(tools.theme.currentData(), self.theme)
        self.assertEqual(tools.items.currentItem().text(), "Home")
        svg = self.root / "original.svg"
        svg.write_text(ICON)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(svg), "")):
            tools.choose.click()
        tools.apply.click()
        self.assertEqual(overrides.icon_path(self.theme, "places", "user-home").read_text(), ICON)
        tools.reset.click()
        self.assertFalse((self.theme / "pfe/places/user-home.svg").exists())
        with patch.object(tray, "discover", return_value=[tray.Item("Chat", "", QImage())]):
            w.tabs.setCurrentIndex(3)
            self.wait_tools()
        self.assertIn("Chat", tools.items.currentItem().text())
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(svg), "")):
            tools.choose.click()
        tools.apply.click()
        self.assertEqual(tray.rules(self.theme)[0]["description"], "Chat")
        w.tabs.setCurrentIndex(4)
        tools.check.click()
        self.wait_tools()
        self.assertIn("Health", tools.result.text())
        w.tabs.setCurrentIndex(0)
        self.assertTrue(w.install_button.isVisible())

    def wait_tools(self):
        for _ in range(250):
            if not self.window.busy:
                return
            QTest.qWait(20)
        self.fail("Tools task did not finish")

    def test_reset_after_editing_tray_match_restores_app_image_and_removes_rule(self):
        from papirus_folder_extras import tray

        w = self.window
        tools = w.tools
        svg = self.root / "original.svg"
        svg.write_text(ICON)
        with patch.object(tray, "discover", return_value=[tray.Item("Chat", "", QImage()), tray.Item("One", "app", QImage())]):
            w.tabs.setCurrentIndex(3)
            self.wait_tools()
        w.refresh_preview()
        tools.match.setText("Chat Window")
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(svg), "")):
            tools.choose.click()
        tools.apply.click()
        tools.items.setCurrentRow(1)
        self.assertFalse(tools.match.isVisible())
        tools.items.setCurrentRow(0)
        self.assertEqual(tools.match.text(), "Chat Window")
        tools.reset.click()
        self.assertEqual(tray.rules(self.theme), [])
        self.assertTrue(tools.items.currentItem().icon().isNull())

    def test_compact_tabs_and_theme_switch_update_system_artwork(self):
        from papirus_folder_extras import overrides

        w = self.window
        w.resize(780, 600)
        overrides.replace_icon(self.theme, "places", "user-home", ICON.encode())
        w.tabs.setCurrentIndex(2)
        QTest.qWait(30)
        self.assertLessEqual(w.tabs.tabRect(4).right(), w.tabs.width())
        old = w.tools.items.currentItem().icon().pixmap(32).toImage()
        w.tools.theme.setCurrentText("Papirus-Dark")
        self.assertNotEqual(old, w.tools.items.currentItem().icon().pixmap(32).toImage())

    def test_refresh_detects_new_themes_and_duplicate_updates_both_views(self):
        w = self.window
        w.tabs.setCurrentIndex(4)
        other = self.root / "icons/Papirus Incoming"
        make_theme(other)
        tools = w.tools
        tools.refresh.click()
        tools.search.setText("Incoming")
        self.assertEqual(tools.theme.currentData(), other)

        def name_copy(dialog):
            dialog.findChild(QLineEdit).setText("Office")
            return QDialog.DialogCode.Accepted

        with patch.object(QDialog, "exec", name_copy):
            tools.duplicate.click()
            self.wait_tools()
        self.assertEqual(tools.theme.currentText(), "Papirus Office", tools.message.text())
        self.assertGreater(w.target_theme.findText("Papirus Office"), 0)
        self.assertGreater(w.base_theme.findText("Papirus Office"), 0)

    def test_malformed_theme_can_be_checked_without_becoming_an_install_target(self):
        w = self.window
        bad = self.root / "icons/Papirus Damaged"
        make_theme(bad)
        (bad / "index.theme").write_text("missing header")
        w.tabs.setCurrentIndex(4)
        tools = w.tools
        tools.reload()
        tools.search.setText("Damaged")
        self.assertEqual(w.target_theme.findText(bad.name), -1)
        tools.check.click()
        self.wait_tools()
        self.assertIn("index.theme", tools.problems.item(0).text())
        self.assertFalse(tools.update.isEnabled())

    def test_late_tray_results_do_not_replace_theme_rows(self):
        from papirus_folder_extras import tray

        w = self.window
        with patch.object(tray, "discover", return_value=[tray.Item("Chat", "", QImage())]):
            w.tabs.setCurrentIndex(3)
            w.tabs.setCurrentIndex(4)
            self.wait_tools()
        self.assertEqual(w.tools.items.currentItem().text(), "Demo")

    def test_tray_refresh_keeps_distinct_images_and_shows_named_attention(self):
        from papirus_folder_extras import tray

        w = self.window
        tools = w.tools
        svg = self.root / "original.svg"
        svg.write_text(ICON)
        idle, unread = [tray.Item("Chat", "", QImage(bytes([v, 20, 30, 255]), 1, 1,
                                                   QImage.Format.Format_RGBA8888).copy()) for v in (10, 80)]
        attention = tray.Item("Chat", "chat-attention", QImage(), "Attention", "NeedsAttention")
        with patch.object(tray, "discover", side_effect=[[idle], [unread, attention], [idle]]), \
             patch.object(QFileDialog, "getOpenFileName", return_value=(str(svg), "")):
            w.tabs.setCurrentIndex(3)
            self.wait_tools()
            self.assertEqual(tools.scope.currentText(), "This Image")
            self.assertEqual(tools.match.text(), idle.fingerprint)
            tools.choose.click()
            tools.apply.click()
            tools.refresh.click()
            self.wait_tools()
            self.assertFalse(tools.reset.isEnabled())
            self.assertEqual(tools.match.text(), unread.fingerprint)
            tools.choose.click()
            tools.apply.click()
            tools.scope.setCurrentText("All States")
            self.assertEqual(tools.match.text(), "Chat")
            tools.choose.click()
            tools.apply.click()
            self.assertEqual({v["match"] for v in tray.rules(self.theme)},
                             {idle.fingerprint, unread.fingerprint, "^Chat$"})
            tools.items.setCurrentRow(1)
            self.assertIn("Attention", tools.items.currentItem().text())
            self.assertIn("Needs Attention", tools.subtitle.text())
            self.assertFalse(tools.scope.isVisible())
            tools.choose.click()
            tools.apply.click()
            self.assertTrue((self.theme / "pfe/panel/chat-attention.svg").is_file())
            tools.refresh.click()
            self.wait_tools()
            self.assertTrue(tools.reset.isEnabled())
            tools.reset.click()
            self.assertEqual({v["match"] for v in tray.rules(self.theme)}, {unread.fingerprint, "^Chat$"})

    def test_compact_tray_keeps_replacement_while_changing_scope_and_protects_embedded_overlay(self):
        from papirus_folder_extras import tray

        w = self.window
        w.resize(780, 600)
        tools = w.tools
        image = QImage(16, 16, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.white)
        title = "Messenger With A Long Tray Application Name"
        rows = [tray.Item(title, "", image), tray.Item(title, "", image, "Overlay")]
        with patch.object(tray, "discover", return_value=rows):
            w.tabs.setCurrentIndex(3)
            self.wait_tools()
        svg = self.root / "replace.svg"
        svg.write_text(ICON)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(svg), "")):
            tools.choose.click()
        tools.scope.setCurrentText("All States")
        self.assertTrue(tools.apply.isEnabled())
        self.assertFalse(tools.items.horizontalScrollBar().isVisible())
        tools.items.setCurrentRow(1)
        self.assertFalse(tools.apply.isEnabled())
        self.assertFalse(tools.scope.isVisible())
        self.assertIn("overlay", tools.note.text())

    def test_tray_control_enables_and_disables_the_bundled_widget(self):
        from PySide6.QtWidgets import QMessageBox

        from papirus_folder_extras import plasma, tray

        w = self.window
        with patch.object(tray, "discover", return_value=[]), patch.object(plasma, "enabled", return_value=False):
            w.tabs.setCurrentIndex(3)
            self.wait_tools()
        control = w.tools.tray_button
        self.assertEqual(control.text(), "Enable Tray…")
        self.assertTrue(control.isEnabled())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
             patch.object(plasma, "configure", side_effect=[True, False]) as configure:
            control.click()
            self.wait_tools()
            self.assertEqual(control.text(), "Disable Tray…")
            configure.assert_called_with(True)
            control.click()
            self.wait_tools()
            configure.assert_called_with(False)
            self.assertEqual(control.text(), "Enable Tray…")

    def test_kde_style_is_opt_in_persistent_and_only_available_with_the_tray(self):
        from papirus_folder_extras import plasma, tray

        w = self.window
        with patch.object(tray, "discover", return_value=[]), patch.object(plasma, "enabled", return_value=True), \
             patch.object(plasma, "configure", return_value=True):
            w.tabs.setCurrentIndex(3)
            self.wait_tools()
            style = w.tools.kde_style
            self.assertTrue(style.isVisible())
            self.assertFalse(style.isChecked())
            style.click()
            self.wait_tools()
            self.assertTrue(plasma.kde_style())
            w.tabs.setCurrentIndex(0)
            self.assertFalse(style.isVisible())
            w.tabs.setCurrentIndex(3)
            self.wait_tools()
            self.assertTrue(style.isChecked())
            style.click()
            self.wait_tools()
            self.assertFalse(plasma.kde_style())
            with patch.object(plasma, "configure", side_effect=ValueError("Upgrade failed")):
                style.click()
                self.wait_tools()
                self.assertFalse(style.isChecked())
                self.assertIn("Upgrade failed", w.tools.message.text())
            with patch.object(plasma, "enabled", return_value=False):
                w.tools.refresh.click()
                self.wait_tools()
                self.assertFalse(style.isEnabled())

    def test_flatpak_writes_themes_to_host_and_keeps_catalogue_private(self):
        from papirus_folder_extras.gui import FolderExtras
        host = self.root / "host"
        make_theme(host / "icons" / "Host Theme")
        with patch.dict(os.environ, FLATPAK_ID="io.github.deathrashed.PapirusFolderExtras",
                        HOST_XDG_DATA_HOME=str(host)):
            window = FolderExtras(QSettings(str(self.root / "sandbox.ini"), QSettings.Format.IniFormat))
            self.addCleanup(window.close)
            self.assertEqual(window.user_roots[0], host / "icons")
            self.assertGreater(window.target_theme.findText("Host Theme"), 0)
            self.assertFalse(window.tabs.isTabEnabled(3))
            self.assertEqual(window.icons.count(), 3)
