"""Run from the project root with python -m scripts.capture_readme /path/to/simple-icons/icons."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from papirus_folder_extras import generate
from papirus_folder_extras.gui import FolderExtras

images = Path(__file__).resolve().parents[1] / "docs/images"


def capture(window, filename):
    QTest.qWait(250)
    if not window.grab().save(str(images / filename)):
        raise OSError(f"Could not write {filename}")


if __name__ == "__main__":
    source = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as scratch:
        os.environ.update(HOME=scratch, XDG_DATA_HOME=scratch, XDG_CONFIG_HOME=scratch,
                          XDG_CACHE_HOME=scratch, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="2")
        root = Path(scratch)
        catalogue = root / "papirus-folder-extras/simple-icons/icons"
        catalogue.mkdir(parents=True)
        for slug in ("android", "apple", "arduino", "audacity", "bitwarden", "blender", "claude",
                     "debian", "discord", "docker", "figma", "firefox", "git", "go", "inkscape",
                     "jellyfin", "krita", "linux", "markdown", "neovim", "obsidian", "python",
                     "rust", "signal", "spotify", "steam", "telegram", "ubuntu"):
            icon = source / (slug + ".svg")
            (catalogue / icon.name).write_bytes(icon.read_bytes())
        theme = root / "icons/Papirus Folder Extras"
        places = root / "Papirus/48x48/places"
        places.mkdir(parents=True)
        template = images.parents[1] / "papirus_folder_extras/assets/default.svg"
        (places / "folder.svg").write_bytes(template.read_bytes())
        generate.main(["--base-theme", str(root / "Papirus"), "--save-theme", str(theme),
                       "--theme-name", theme.name, "--theme-variant", "dark",
                       "--palette", "#ffda21", "#a07e00", "#302713"])
        places = theme / "48x48/places"
        (root / "kdeglobals").write_text("[Icons]\nTheme=Papirus Folder Extras\n")
        app = QApplication([])
        palette = app.palette()
        for role, colour in {
            "Window": "#1d1f23", "Base": "#24272c", "Button": "#31353a",
            "WindowText": "#f2f4f7", "Text": "#f2f4f7", "ButtonText": "#f2f4f7",
            "Highlight": "#405878", "HighlightedText": "#ffffff",
        }.items():
            palette.setColor(QPalette.ColorRole[role], QColor(colour))
        app.setPalette(palette)
        window = FolderExtras(QSettings(str(root / "preview.ini"), QSettings.Format.IniFormat))
        window.resize(965, 790)
        window.show()
        window.base_theme.setCurrentText(theme.name)
        assert window.theme_ink == "#302713"
        item, = window.icons.findItems("Python", Qt.MatchFlag.MatchExactly)
        window.icons.setCurrentItem(item)
        item.setCheckState(Qt.CheckState.Checked)
        window.adjust.click()
        window.zoom.setValue(115)
        window.icons.scrollToBottom()
        capture(window, "placement.png")
        window.select_all.click()
        window.install_button.click()
        for _ in range(200):
            if not window.busy:
                break
            QTest.qWait(50)
        assert len(list(places.glob("folder-extra-*.svg"))) == window.icons.count() > 0, window.status.text()
        window.installed_grid.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        window.tabs.setCurrentIndex(1)
        capture(window, "installed.png")
        assert window.installed_grid.verticalScrollBar().maximum() == 0, "Installed grid is clipped"
        window.tabs.setCurrentIndex(2)
        window.tools.theme.setCurrentText(theme.name)
        window.tools.replacement.setText("folder-extra-python")
        assert window.tools.apply.isEnabled(), window.tools.message.text()
        capture(window, "system.png")
        window.close()
