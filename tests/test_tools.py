import json
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_generate import BASE, ICON, make_theme, make_variants

from papirus_folder_extras import installation


class ToolsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        make_variants(self.root / "system")
        env = patch.dict(os.environ, {"XDG_DATA_HOME": str(self.root), "XDG_DATA_DIRS": str(self.root / "system")})
        env.start()
        self.addCleanup(env.stop)
        self.base = self.root / "icons/Gold"
        self.places = make_theme(self.base)
        (self.places / "user-home.svg").symlink_to("folder.svg")
        (self.base / "index.theme").write_text(
            "[Icon Theme]\nName=Gold\nInherits=Papirus-Dark\nDirectories=48x48/places\n"
            "[48x48/places]\nContext=Places\nSize=48\nType=Fixed\n")

    def test_replacements_take_priority_and_reset_reveals_original_link(self):
        from papirus_folder_extras.overrides import icon_path, replace_icon

        original = self.places / "user-home.svg"
        for group, name in (("places", "user-home"), ("devices", "computer"), ("panel", "wallet-open")):
            replace_icon(self.base, group, name, ICON.encode())
            saved = icon_path(self.base, group, name)
            self.assertEqual(saved.read_text(), ICON)
            header = installation.theme_index(self.base)["Icon Theme"]
            self.assertIn(str(saved.parent.relative_to(self.base)), header["Directories"])
            self.assertTrue(header["Directories"].startswith("pfe/"))
        self.assertTrue(original.is_symlink())
        self.assertEqual(original.read_text(), BASE)
        replace_icon(self.base, "places", "user-home", None)
        self.assertEqual(icon_path(self.base, "places", "user-home").read_text(), BASE)
        self.assertFalse(saved.is_symlink())
        self.assertEqual(saved.read_text(), ICON)

    def test_bad_svg_unsafe_names_and_linked_destinations_are_rejected(self):
        from papirus_folder_extras.overrides import replace_icon

        original = (self.base / "index.theme").read_bytes()
        for name, data in [("../x", ICON.encode()), ("x", b'<svg viewBox="0 0 2 2"><script/></svg>')]:
            with self.assertRaises(ValueError):
                replace_icon(self.base, "panel", name, data)
        (self.base / "pfe").symlink_to(self.root)
        with self.assertRaises(ValueError):
            replace_icon(self.base, "places", "user-home", ICON.encode())
        self.assertEqual((self.base / "index.theme").read_bytes(), original)

    def test_theme_health_rebuild_refresh_and_export_keep_custom_artwork(self):
        from papirus_folder_extras import artwork, library, overrides

        (self.places / "folder-tools.svg").write_text(
            artwork.render(BASE, ICON, "#ffffff", False, source="custom-icons:tools"))
        overrides.replace_icon(self.base, "devices", "computer", ICON.encode())
        target = self.root / "icons/Papirus Work"
        library.create(self.base, target, "light")
        self.assertEqual(library.health(target), [])
        self.assertEqual(overrides.icon_path(target, "devices", "computer").read_bytes(), ICON.encode())
        alias = target / "48x48/apps/alias.svg"
        alias.unlink()
        alias.symlink_to("gone.svg")
        small = target / "16x16/places/folder-tools.svg"
        small.unlink()
        report = " ".join(library.health(target))
        self.assertIn("alias.svg", report)
        self.assertIn("folder-tools.svg", report)
        stock = self.root / "system/icons/Papirus/48x48/apps/editor.svg"
        stock.write_text(ICON.replace("Example Brand", "New Version"))
        backup = library.rebuild(target)
        self.assertTrue((backup / "48x48/apps/alias.svg").is_symlink())
        self.assertEqual(library.health(target), [])
        self.assertEqual(alias.read_text(), stock.read_text())
        self.assertTrue(small.is_file())
        duplicate = target.with_name("Papirus Office")
        library.duplicate(target, duplicate)
        self.assertEqual(installation.theme_index(duplicate)["Icon Theme"]["Name"], duplicate.name)
        archive = self.root / "Office.tar.gz"
        library.export(duplicate, archive)
        with tarfile.open(archive) as bundle:
            self.assertEqual(bundle.extractfile("Papirus Office/pfe/devices/computer.svg").read(), ICON.encode())
            self.assertTrue(bundle.getmember("Papirus Office/48x48/apps/alias.svg").issym())
            self.assertIn("Papirus Office/index.theme", bundle.getnames())

    def test_export_never_follows_external_links_or_overwrites_an_archive(self):
        from papirus_folder_extras import library

        target = self.root / "icons/Papirus Test"
        library.create(self.base, target, "dark")
        secret = self.root / "unrelated"
        secret.write_text("private")
        leak = target / "48x48/apps/escape.svg"
        leak.symlink_to(secret)
        archive = self.root / "test.tar.gz"
        with self.assertRaises(ValueError):
            library.export(target, archive)
        self.assertFalse(archive.exists())
        leak.unlink()
        archive.write_text("existing")
        with self.assertRaises((ValueError, FileExistsError)):
            library.export(target, archive)
        self.assertEqual(archive.read_text(), "existing")

    def test_status_notifiers_and_panel_colorizer_rules(self):
        from papirus_folder_extras import tray

        def get(service, path, interface, prop):
            if prop == "RegisteredStatusNotifierItems":
                return [":1.2/StatusNotifierItem", ":1.3/StatusNotifierItem", ":1.4/StatusNotifierItem"]
            return {"Id": service, "IconName": {":1.2": "wallet-open", ":1.3": "", ":1.4": "/tmp/app.png"}[service],
                    "IconPixmap": [[1, 1, [255, 10, 20, 30]]]}[prop]

        with patch.object(tray, "property_value", get):
            items = tray.discover()
        self.assertEqual([item.kind for item in items], ["Theme", "Embedded", "File"])
        self.assertEqual(items[0].key, "wallet-open")
        self.assertEqual(items[1].image.pixelColor(0, 0).name(), "#0a141e")
        tray.replace(self.base, "copyq-normal", "CopyQ (Test)", ICON.encode())
        tray.replace(self.base, "chat-tray", "Chat", ICON.encode())
        out = self.root / "trayIconReplacements.json"
        out.write_text('[{"match":"^Other$","icon":"old"}]')
        tray.export_rules(self.base, out)
        rules = json.loads(out.read_text())
        self.assertEqual(len(rules), 3)
        self.assertEqual(rules[0]["icon"], "old")
        self.assertEqual(rules[1], {"description": "CopyQ (Test)", "enabled": True,
                                    "match": r"^CopyQ\ \(Test\)$", "icon": "copyq-normal"})
        tray.replace(self.base, "chat-tray", "Chat", None)
        self.assertEqual(len(tray.rules(self.base)), 1)

    def test_desktop_entries_include_flatpak_and_steam_names_and_keep_local_precedence(self):
        from papirus_folder_extras.overrides import applications

        for sub, label in (("", "My Game"), ("system", "Game")):
            apps = self.root / sub / "applications"
            apps.mkdir()
            (apps / "steam.desktop").write_text(f"[Desktop Entry]\nName={label}\nIcon=steam_icon_42\n")
        (apps / "org.demo.Editor.desktop").write_text("[Desktop Entry]\nName=Editor\nIcon=org.demo.Editor\n")
        self.assertEqual(applications(), [("Editor", "org.demo.Editor"), ("My Game", "steam_icon_42")])

    def test_new_theme_and_repair_keep_tray_rules(self):
        from papirus_folder_extras import library, tray

        tray.replace(self.base, "chat-tray", "Chat", ICON.encode())
        target = self.root / "icons/Papirus Work"
        library.create(self.base, target, "dark")
        self.assertEqual(tray.rules(target), tray.rules(self.base))
        library.rebuild(target)
        self.assertEqual(tray.rules(target), tray.rules(self.base))

    def test_trash_override_does_not_hide_inherited_original_during_rebuild(self):
        from papirus_folder_extras import library, overrides

        parent = self.root / "icons/Custom"
        header = self.base / "index.theme"
        header.write_text(header.read_text().replace("Inherits=Papirus-Dark", "Inherits=Custom"))
        trash = parent / "scalable/places"
        trash.mkdir(parents=True)
        (trash / "user-trash.svg").write_text(BASE)
        with (parent / "index.theme").open("a") as stream:
            stream.write("[Icon Theme]\nDirectories=scalable/places\n[scalable/places]\nSize=48\n")
        overrides.replace_icon(self.base, "places", "user-trash", ICON.encode())
        target = self.root / "icons/Papirus Work"
        library.create(self.base, target, "dark")
        overrides.replace_icon(target, "places", "user-trash", None)
        self.assertEqual(overrides.icon_path(target, "places", "user-trash").read_text(), BASE)

    def test_duplicate_materialises_exact_installed_variant_links(self):
        from papirus_folder_extras import library

        original = self.root / "system/icons/Papirus-Dark/48x48/places/user-desktop.svg"
        (self.places / original.name).symlink_to(original)
        target = self.root / "icons/Papirus Office"
        library.duplicate(self.base, target)
        clone = target / "48x48/places/user-desktop.svg"
        self.assertFalse(clone.is_symlink())
        self.assertEqual(clone.read_bytes(), original.read_bytes())

    def test_health_reports_loss_of_whole_stock_section(self):
        from papirus_folder_extras import library

        target = self.root / "icons/Papirus Work"
        library.create(self.base, target, "dark")
        self.assertEqual(library.health(target), [])
        (target / "48x48/apps").rename(target / "48x48/renamed")
        index = target / "index.theme"
        index.write_text(index.read_text().replace(",48x48/apps", ""))
        self.assertIn("Missing registration · 48x48/apps", library.health(target))

    def test_incomplete_tray_edit_cannot_leave_an_unusable_replacement(self):
        from papirus_folder_extras import tray

        with self.assertRaises(ValueError):
            tray.replace(self.base, "pfe-tray-chat", "Bad\nName", ICON.encode())
        self.assertFalse((self.base / "pfe/panel/pfe-tray-chat.svg").exists())
        tray.replace(self.base, "pfe-tray-chat", "Chat", ICON.encode())
        tray.replace(self.base, "pfe-tray-chat", "Chat Window", ICON.encode())
        self.assertEqual([v["description"] for v in tray.rules(self.base)], ["Chat Window"])

    def test_check_for_missing_registered_override_and_small_hidpi(self):
        from papirus_folder_extras import artwork, library, overrides

        (self.places / "folder-tools.svg").write_text(
            artwork.render(BASE, ICON, "#ffffff", False, source="custom-icons:tools"))
        (self.base / "48x48@2x").symlink_to("48x48")
        with (self.base / "index.theme").open("a") as stream:
            stream.write("[48x48@2x/places]\nSize=48\n")
        overrides.replace_icon(self.base, "devices", "computer", ICON.encode())
        index = self.base / "index.theme"
        index.write_text(index.read_text().replace("pfe/devices,48x48/places", "48x48/places,48x48@2x/places"))
        report = " ".join(library.health(self.base))
        self.assertIn("pfe/devices", report)
        self.assertIn("16x16@2x/places/folder-tools.svg", report)

    def test_rule_export_uses_panel_colorizers_home_relative_import_location(self):
        from papirus_folder_extras import tray

        with patch.dict(os.environ, HOME=str(self.root), XDG_CONFIG_HOME=str(self.root / "other")):
            self.assertEqual(tray.colorizer_file(), self.root / ".config/panel-colorizer/trayIconReplacements.json")

    def test_health_flags_inherited_home_and_desktop_until_repaired_in_the_overlay_palette(self):
        from papirus_folder_extras import library, overrides

        (self.base / library.METADATA).write_text('{"ink":"#302713"}')
        (self.places / "folder.svg").write_text(BASE.replace("#5294e2", "#ffda21").replace("#4877b1", "#a07e00"))
        (self.places / "user-home.svg").rename(self.places / "folder-home.svg")
        issues = " ".join(library.health(self.base))
        for name in ("user-home", "user-desktop"):
            self.assertIn(name, issues)
        library.rebuild(self.base)
        self.assertEqual(library.health(self.base), [])
        for name in ("user-home", "user-desktop"):
            icon = overrides.icon_path(self.base, "places", name)
            self.assertIn("#ffda21", icon.read_text())
        self.assertIn("#302713", overrides.icon_path(self.base, "places", "user-desktop").read_text())

    def test_tray_discovers_separate_attention_and_overlay_icons_and_current_status(self):
        from papirus_folder_extras import tray

        props = {"RegisteredStatusNotifierItems": [":1.2/StatusNotifierItem"], "Id": "Chat",
                 "Status": "NeedsAttention", "IconName": "chat-online", "AttentionIconName": "chat-unread",
                 "OverlayIconPixmap": [[1, 1, [255, 20, 30, 40]]]}
        with patch.object(tray, "property_value", side_effect=lambda *args: props.get(args[-1], "")):
            items = tray.discover()
        self.assertEqual([item.role for item in items], ["Normal", "Attention", "Overlay"])
        self.assertEqual([item.key for item in items[:2]], ["chat-online", "chat-unread"])
        self.assertEqual(items[0].status, "NeedsAttention")
        self.assertEqual(items[2].image.pixelColor(0, 0).name(), "#141e28")

    def test_distinct_tray_images_precede_the_app_fallback_and_reset_individually(self):
        from PySide6.QtGui import QImage

        from papirus_folder_extras import tray

        items = [tray.Item("Chat", "", QImage(pixels, 1, 1, QImage.Format.Format_RGBA8888).copy())
                 for pixels in (bytes([10, 20, 30, 255]), bytes([40, 50, 60, 255]))]
        idle, alert = items
        self.assertEqual(idle.fingerprint, "4ca416c56bbe9e08d26a336c1a836924e362ec44")
        self.assertNotEqual(idle.key, alert.key)
        tray.replace(self.base, idle.app_key, "Chat", ICON.encode())
        out = self.root / "rules.json"
        out.write_text('[{"match":"^Chat.*","icon":"legacy","enabled":true}]')
        tray.export_rules(self.base, out)
        for item in items:
            tray.replace(self.base, item.key, item.title, ICON.encode(), fingerprint=item.fingerprint)
        tray.export_rules(self.base, out)
        rules = json.loads(out.read_text())
        self.assertEqual([rule["match"] for rule in rules],
                         [idle.fingerprint, "77e5136f10c42214f9a79e1d76a5a18c90efd631", "^Chat.*", "^Chat$"])
        tray.replace(self.base, alert.key, "Chat", None)
        self.assertEqual({v["icon"] for v in tray.rules(self.base)}, {idle.key, idle.app_key})
        self.assertFalse((self.base / "pfe/panel" / (alert.key + ".svg")).exists())
        with self.assertRaises(ValueError):
            tray.replace(self.base, alert.key, "Chat", ICON.encode(), fingerprint=".*")

    def test_apps_can_share_a_tray_image_without_sharing_replacements(self):
        from papirus_folder_extras import tray

        for app in ("Work", "Personal"):
            tray.replace(self.base, app, app, ICON.encode(), fingerprint="a" * 40)
        self.assertEqual([v["description"] for v in tray.rules(self.base)], ["Work", "Personal"])
