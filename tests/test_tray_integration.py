"""Run the panel component with the desktop's Qt, independently of the app's Qt."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_generate import ICON, make_theme

from papirus_folder_extras import tray


class PlasmaTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, HOME=str(self.root), XDG_DATA_HOME=str(self.root),
                         XDG_CONFIG_HOME=str(self.root), QT_QPA_PLATFORM="offscreen", QT_FORCE_STDERR_LOGGING="1")
        env.start()
        self.addCleanup(env.stop)

    @unittest.skipUnless(shutil.which("pkg-config") and shutil.which("c++"), "Qt build tools required")
    def test_plasma_uses_active_theme_image_then_fallback_and_restores_on_reset(self):
        from papirus_folder_extras import plasma

        if subprocess.run(["pkg-config", "--exists", "Qt6Gui", "Qt6Qml"], check=False).returncode:
            self.skipTest("Qt 6 development files required")
        qml = Path(subprocess.check_output(
            ["pkg-config", "--variable=bindir", "Qt6Core"], text=True).strip()) / "qml"
        if not qml.is_file():
            self.skipTest("Qt 6 QML runner required")
        theme = self.root / "icons/Gold"
        make_theme(theme)
        (self.root / "kdeglobals").write_text("[Icons]\nTheme=Gold\n")
        tray.replace(theme, "pfe-tray-chat", "Chat", ICON.encode())
        image = self.root / "unread.png"
        from PySide6.QtGui import QColor, QImage
        bitmap = QImage(16, 16, QImage.Format.Format_ARGB32)
        bitmap.fill(0xff112233)
        self.assertTrue(bitmap.save(str(image)))
        item = tray.Item("Chat", str(image), bitmap)
        tray.replace(theme, item.key, item.title, ICON.encode(), fingerprint=item.fingerprint)
        vector = self.root / "file.svg"
        vector.write_text(ICON)
        vector_item = tray.Item("Vector", str(vector), QImage(str(vector)))
        tray.replace(theme, vector_item.key, vector_item.title, ICON.encode(), fingerprint=vector_item.fingerprint)

        # Compare the returned QIcon through the same pixmap matching path as actual tray artwork.
        badge = self.root / "badge.png"
        bitmap.fill(0xffffffff)
        bitmap.setPixelColor(14, 14, QColor("#ef2244"))
        self.assertTrue(bitmap.save(str(badge)))
        for ink in ("#232629", "#eff0f1"):
            bitmap.fill(QColor(ink))
            bitmap.setPixelColor(14, 14, QColor("#ef2244"))
            expected = tray.Item(ink, "", bitmap)
            tray.replace(theme, expected.key, expected.title, ICON.encode(), fingerprint=expected.fingerprint)
        logo = self.root / "logo.png"
        bitmap.fill(0xff3b82f6)
        bitmap.setPixel(8, 8, 0xffffffff)
        self.assertTrue(bitmap.save(str(logo)))
        bitmap.fill(0)
        bitmap.setPixel(8, 8, 0xffeff0f1)
        arrow = tray.Item("Arrow", "", bitmap)
        tray.replace(theme, arrow.key, arrow.title, ICON.encode(), fingerprint=arrow.fingerprint)
        package = plasma.install()
        self.assertTrue((package / "contents/ui/main.qml").is_file())
        check = package / "contents/ui/check.qml"
        check.write_text(f"""
import QtQuick
import "native" as Native
Item {{
    Native.TrayRules {{ id: rules }}
    Component.onCompleted: {{
        if (rules.kdeStyle !== false) {{ Qt.exit(4); return }}
        const exact = rules.lookup("Chat", "", "", "{image}")
        const fallback = rules.lookup("Chat", "", "", "")
        const wrong = rules.lookup("Other", "", "", "{image}")
        const vector = rules.lookup("Vector", "", "", "{vector}")
        if (!vector.endsWith("/{vector_item.key}.svg") || !exact.endsWith("/{item.key}.svg") || !fallback.endsWith("/pfe-tray-chat.svg") || wrong)
            Qt.exit(2)
        else {{
            console.warn("matched")
            waiting = true
        }}
    }}
    property bool waiting: false
    Connections {{
        target: rules
        function onChanged() {{
            if (!waiting || !rules.kdeStyle) return
            for (const ink of ["#232629", "#eff0f1"]) {{
                const styled = rules.styled(rules.artwork("{badge}"), "", ink, 16)
                if (!rules.lookup(ink, "", styled, "")) {{ Qt.exit(5); return }}
            }}
            const arrow = rules.styled(rules.artwork("{logo}"), "", "#eff0f1", 16)
            if (!rules.lookup("Arrow", "", arrow, "")) {{ Qt.exit(6); return }}
            if (rules.styled(rules.artwork("{badge}"), "alert-symbolic", "#232629", 16)) {{ Qt.exit(7); return }}
            if (!rules.lookup("Chat", "", "", "{image}")) Qt.quit()
        }}
    }}
    Timer {{
        running: true
        interval: 2500
        onTriggered: Qt.exit(3)
    }}
}}
""")
        with subprocess.Popen([qml, str(check)], stderr=subprocess.PIPE, text=True) as process:
            for line in process.stderr:
                if "matched" in line:
                    break
            else:
                self.fail("QML runner exited before the image rule matched")
            with patch.object(plasma, "configure", return_value=True):
                plasma.set_kde_style(True)
            tray.replace(theme, item.key, "Chat", None)
            tray.replace(theme, item.app_key, "Chat", None)
            _, errors = process.communicate(timeout=8)
            self.assertEqual(process.returncode, 0, errors)

    def test_enable_twice_preserves_existing_widget_and_rejects_linked_packages(self):
        from papirus_folder_extras import plasma

        with patch.object(plasma, "build_plugin", side_effect=lambda output: output.write_bytes(b"test")):
            package = plasma.install()
            self.assertEqual(plasma.install(), package)
            original = package.rename(self.root / "original")
            package.symlink_to(original)
            with self.assertRaises(ValueError):
                plasma.install()

    def test_install_leaves_existing_widget_and_style_alone(self):
        from papirus_folder_extras import plasma

        old = self.root / "plasma/plasmoids" / plasma.LEGACY_WIDGET
        old.mkdir(parents=True)
        (old / "metadata.json").write_text("previous")
        with patch.object(plasma, "build_plugin", side_effect=lambda output: output.write_bytes(b"new")):
            package = plasma.install()
        self.assertEqual((old / "metadata.json").read_text(), "previous")
        self.assertEqual((package / "contents/ui/native" / plasma.PLUGIN).read_bytes(), b"new")
        self.assertFalse(plasma.kde_style())
        (package / "metadata.json").write_text("{}")
        with self.assertRaises(ValueError):
            plasma.install()
