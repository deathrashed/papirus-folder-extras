import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from papirus_folder_extras import generate

CLI = Path(__file__).resolve().parents[1] / "generate.py"
BASE = """<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48">
<path style="fill:#4877b1" d="M4 4H44V36H4Z"/>
<rect style="fill:#e4e4e4" x="6" y="12" width="36" height="16"/>
<rect style="fill:#5294e2" x="4" y="16" width="40" height="26"/>
</svg>"""
ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<title>Example Brand</title><path d="M0 0h24v24H0Z"/>
</svg>"""


def make_theme(directory):
    places = directory / "48x48" / "places"
    places.mkdir(parents=True)
    (places / "folder.svg").write_text(BASE)
    (directory / "index.theme").write_text("[Icon Theme]\nName=Example\n")
    return places


def make_variants(data):
    icons = data / "icons"
    apps = icons / "Papirus/48x48/apps"
    apps.mkdir(parents=True)
    (apps / "editor.svg").write_text(ICON)
    (apps / "alias.svg").symlink_to("editor.svg")
    for mode, fallback in (("Dark", "breeze-dark"), ("Light", "breeze")):
        theme = icons / ("Papirus-" + mode)
        places = make_theme(theme)
        for name in ("user-home", "folder-video"):
            (places / (name + ".svg")).symlink_to("folder-blue.svg")
        (places / "folder-desktop.svg").symlink_to("user-desktop.svg")
        (places / "user-desktop.svg").write_text(BASE.replace("#4877b1", "#1d344f"))
        (places / "folder-blue.svg").write_text(BASE)
        (places / "folder-blue-documents.svg").write_text(BASE)
        (places / "folder-videos.svg").symlink_to("folder-video.svg")
        (theme / "48x48/apps").symlink_to("../../Papirus/48x48/apps")
        (theme / "icon-theme.cache").write_text("stale")
        (theme / "index.theme").write_text(
            f"[Icon Theme]\nName={mode}\nName[de]=Alt\nHidden=true\nInherits={fallback},hicolor\n"
            "Directories=48x48/places,48x48/apps\n[48x48/apps]\nContext=Applications\nSize=48\n"
            "[48x48/places]\nContext=Places\nSize=48\n")


class GenerateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        make_variants(self.data)
        env = patch.dict(os.environ, {"XDG_DATA_DIRS": str(self.data), "XDG_DATA_HOME": str(self.data)})
        env.start()
        self.addCleanup(env.stop)

    def test_saved_theme_keeps_inherited_scalable_trash_and_its_aliases(self):
        base = self.data / "icons/Yellow"
        make_theme(base)
        (base / "index.theme").write_text("[Icon Theme]\nName=Yellow\nInherits=Papirus Fedora\n")
        parent = self.data / "icons/Papirus Fedora"
        trash = parent / "scalable/places"
        trash.mkdir(parents=True)
        (parent / "index.theme").write_text(
            "[Icon Theme]\nDirectories=scalable/places\n[scalable/places]\nContext=Places\nSize=48\n")
        empty = ICON.replace("Example Brand", "Empty")
        full = ICON.replace("Example Brand", "Full")
        (trash / "user-trash.svg").write_text(empty)
        (trash / "user-trash-full.svg").write_text(full)
        (trash / "xfce-trash-full.svg").symlink_to("user-trash-full.svg")
        stock = self.data / "icons/Papirus-Light/48x48/places"
        (stock / "user-trash.svg").write_text(ICON)
        (stock / "trashcan_empty.svg").symlink_to("user-trash.svg")
        target = self.data / "Papirus Gold"
        result = subprocess.run([sys.executable, "-B", str(CLI), "--base-theme", str(base),
                                 "--save-theme", str(target), "--theme-name", "Gold", "--theme-variant", "light",
                                 "--palette", "#ffda21", "#a07e00", "#302713"], check=False, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        parent.rename(self.data / "removed")
        for size in ("16x16", "48x48", "scalable"):
            places = target / size / "places"
            self.assertEqual((places / "user-trash.svg").read_text(), empty)
            self.assertEqual((places / "user-trash-full.svg").read_text(), full)
        self.assertEqual((target / "48x48/places/trashcan_empty.svg").read_text(), empty)
        self.assertEqual((target / "scalable/places/xfce-trash-full.svg").read_text(), full)
        self.assertIn("scalable/places", (target / "index.theme").read_text())
        self.assertEqual((stock / "user-trash.svg").read_text(), ICON)

    def test_stock_trash_takes_priority_over_unrelated_fallback_artwork(self):
        stock = self.data / "icons/Papirus-Dark"
        (stock / "48x48/places/user-trash.svg").write_text(ICON)
        fallback = self.data / "icons/hicolor"
        places = fallback / "scalable/places"
        places.mkdir(parents=True)
        (fallback / "index.theme").write_text(
            "[Icon Theme]\nDirectories=scalable/places\n[scalable/places]\nContext=Places\nSize=48\n")
        (places / "user-trash.svg").write_text(ICON.replace("Example Brand", "Fallback"))
        target = self.data / "Saved"
        result = subprocess.run([sys.executable, "-B", str(CLI), "--base-theme", str(stock),
                                 "--save-theme", str(target), "--theme-name", "Test"], check=False, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((target / "48x48/places/user-trash.svg").read_text(), ICON)

    def test_shared_symbolic_icon_keeps_its_source_when_local_panel_art_differs(self):
        stock = self.data / "icons/Papirus-Light"
        shared = self.data / "icons/Papirus"
        symbolic = shared / "22x22/symbolic/status"
        symbolic.mkdir(parents=True)
        for theme in (shared, stock):
            panel = theme / "22x22/panel"
            panel.mkdir(parents=True)
            (panel / "trash.svg").write_text(ICON.replace("Example Brand", theme.name))
        (symbolic / "full-symbolic.svg").symlink_to("../../panel/trash.svg")
        (stock / "22x22/symbolic").symlink_to("../../Papirus/22x22/symbolic")
        target = self.data / "Saved"
        result = subprocess.run([sys.executable, "-B", str(CLI), "--base-theme", str(stock),
                                 "--save-theme", str(target), "--theme-name", "Test"], check=False, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        shared.rename(self.data / "removed")
        self.assertEqual((target / "22x22/panel/trash.svg").read_text(), ICON.replace("Example Brand", "Papirus-Light"))
        self.assertEqual((target / "22x22/symbolic/status/full-symbolic.svg").read_text(),
                         ICON.replace("Example Brand", "Papirus"))

    def test_sparse_base_keeps_managed_icons_and_home_in_every_size(self):
        from papirus_folder_extras import artwork

        base = self.data / "Overlay"
        places = make_theme(base)
        (places / "folder-project.svg").write_text(
            artwork.render(BASE, ICON, "#ffffff", False, source="custom-icons:project"))
        (places / "folder-project-documents.svg").write_text(
            artwork.render(BASE, ICON, "#ffffff", False, source="custom-icons:docs"))
        places.parent.rename(base / "scalable")
        target = self.data / "Papirus Gold"
        result = subprocess.run([sys.executable, "-B", str(CLI), "--base-theme", str(base),
                                 "--save-theme", str(target), "--theme-name", "Gold",
                                 "--palette", "#ffda21", "#a07e00", "#302713"], check=False, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for size in ("48x48", "scalable"):
            for icon in ("folder-project", "folder-project-documents", "user-home", "user-desktop", "folder-desktop"):
                self.assertIn("#ffda21", (target / size / "places" / (icon + ".svg")).read_text())

    def test_invalid_theme_name_or_missing_variant_leaves_no_theme(self):
        base = self.data / "icons/Papirus-Dark"
        target = self.data / "New"
        for name, mode in (("../bad", "dark"), ("Papirus", "dark"), ("New", "light")):
            if mode == "light":
                (self.data / "icons/Papirus-Light").rename(self.data / "missing")
            result = subprocess.run([sys.executable, "-B", str(CLI), "--base-theme", str(base),
                                     "--save-theme", str(target), "--theme-name", name,
                                     "--theme-variant", mode], check=False, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(target.exists())

    def test_full_light_theme_has_standalone_apps_and_recoloured_places(self):
        from papirus_folder_extras.installation import theme_index

        base = self.data / "Base"
        make_theme(base)
        target = self.data / "Papirus Solar Gold"
        (self.data / "logo.svg").write_text(ICON)
        result = subprocess.run([
            sys.executable, "-B", str(CLI), "--base-theme", str(base), "--save-theme", str(target),
            "--theme-name", "Solar Gold", "--theme-variant", "light", "--custom-icons", str(self.data),
            "--palette", "#ffda21", "#a07e00", "#302713",
        ], check=False, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        index = theme_index(target)
        header = index["Icon Theme"]
        self.assertEqual(header["Name"], target.name)
        self.assertNotIn("Name[de]", header)
        self.assertNotIn("Hidden", header)
        self.assertEqual(header["Inherits"], "breeze,hicolor")
        self.assertIn("48x48/apps", header["Directories"])
        self.assertEqual(index["48x48/apps"]["Context"], "Applications")
        self.assertFalse((target / "icon-theme.cache").exists())
        (self.data / "icons").rename(self.data / "uninstalled")
        alias = target / "48x48/apps/alias.svg"
        self.assertTrue(alias.is_symlink())
        self.assertEqual(alias.read_text(), ICON)
        places = target / "48x48/places"
        for name in ("folder", "user-home", "user-desktop", "folder-video", "folder-videos"):
            self.assertIn("#ffda21", (places / (name + ".svg")).read_text())
        self.assertEqual((places / "folder-blue.svg").read_text(), BASE)
        self.assertIn("#444444", (target / "16x16/places/folder-extra-custom-logo.svg").read_text())

    def test_save_rejects_broken_aliases_and_preserves_existing_destination(self):
        base = self.data / "icons/Papirus-Light"
        target = self.data / "New"
        alias = base / "48x48/apps/broken.svg"
        alias.symlink_to("missing.svg")
        command = [sys.executable, "-B", str(CLI), "--base-theme", str(base),
                   "--save-theme", str(target), "--theme-name", "New"]
        result = subprocess.run(command, check=False, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(target.exists())
        alias.unlink()
        target.mkdir()
        (target / "notes").write_text("original")
        result = subprocess.run(command, check=False, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((target / "notes").read_text(), "original")

    def test_save_rejects_external_links_without_publishing_a_partial_theme(self):
        base = self.data / "icons/Papirus-Dark"
        (base / "unsafe").symlink_to(self.data)
        target = self.data / "New"
        result = subprocess.run([sys.executable, "-B", str(CLI), "--base-theme", str(base),
                                 "--save-theme", str(target), "--theme-name", "New"], check=False, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(target.exists())

    def test_saved_theme_updates_group_ink_and_strokes_but_preserves_coloured_artwork(self):
        from papirus_folder_extras import artwork, installation

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            theme = root / "Old"
            places = make_theme(theme)
            mark = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
                    '<g fill="#ffffff"><path d="M15 20h18v18H15Z"/></g>'
                    '<path fill="none" stroke="#ffffff" d="M15 20h18"/>'
                    '<path fill="#ff9900" d="M15 20h6v6H15Z"/></svg>')
            old = places / "folder-one.svg"
            old.write_text(artwork.render(BASE, mark, "#ffffff", False, source="custom-icons:one",
                                          preserve_emblem=True, label="One"))
            target = root / "New"
            subprocess.run([sys.executable, "-B", str(CLI), "--base-theme", str(theme),
                            "--save-theme", str(target), "--theme-name", "New",
                            "--palette", "#ffda21", "#a07e00", "#302713"], check=True, capture_output=True)
            saved = target / "48x48/places/folder-one.svg"
            group = ET.parse(saved).getroot()[-1]
            self.assertEqual(group.get("color"), "#302713")
            self.assertEqual(group[0].get("fill"), "#302713")
            self.assertEqual(group[1].get("stroke"), "#302713")
            self.assertEqual(group[1].get("fill"), "none")
            self.assertEqual(group[2].get("fill"), "#ff9900")
            self.assertEqual(installation.managed_info(saved), ("custom-icons:one", "One"))
            self.assertEqual(installation.managed_info(target / "16x16/places/folder-one.svg"),
                             ("custom-icons:one", "One"))

    def test_export_and_saved_theme_have_standalone_small_icons_even_without_a_small_base(self):
        from papirus_folder_extras import installation

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            theme = root / "Example-Dark"
            make_theme(theme)
            (theme / "48x48@2x").symlink_to("48x48")
            (root / "sample.svg").write_text(ICON)
            for option in ("--output", "--save-theme"):
                target = root / option
                result = subprocess.run([
                    sys.executable, "-B", str(CLI), "--base-theme", str(theme), option, str(target),
                    "--theme-name", "New", "--custom-icons", str(root), "--design", "dark-paper",
                ], check=False, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                for size in ("16x16", "16x16@2x"):
                    small = target / size / "places/folder-extra-custom-sample.svg"
                    self.assertEqual(installation.managed_source(small), "custom-icons:sample")
                    self.assertIn("#dfdfdf", small.read_text())
                    self.assertNotIn("#2c2c2c", small.read_text())
                if option == "--save-theme":
                    self.assertIn("16x16", installation.install_folders(target))
                    self.assertEqual(installation.theme_index(target)["16x16@2x/places"]["Scale"], "2")
                    self.assertIn("#2c2c2c", (target / "48x48/places/folder.svg").read_text())

    def test_saved_theme_keeps_named_copy_and_updates_curated_fallback(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            base = root / "theme"
            places = make_theme(base)
            (places / "folder-python.svg").write_text(BASE)
            (root / "folder-python.svg").write_text(ICON)
            for target, options in ((["--install", str(base)], {}), (["--install", str(base)], {"name": "Code & Docs"}),
                                    (["--save-theme", str(root / "new"), "--theme-name", "New"], {})):
                batch = [["curated", str(root), {"python": options}]]
                result = subprocess.run([sys.executable, "-B", str(CLI), "--base-theme",
                                         str(base), *target, "--batch", "--fixed"], check=False, input=json.dumps(batch),
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            saved = root / "new/48x48/places"
            self.assertTrue((saved / "folder-extra-python.svg").is_file())
            self.assertEqual(ET.parse(saved / "folder-code-docs.svg").getroot().get("data-pfe-name"), "Code & Docs")

    def test_custom_names_cannot_escape_the_theme_or_collide_in_a_batch(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            places = make_theme(root / "theme")
            for slug in ("one", "two"):
                (root / f"{slug}.svg").write_text(ICON)
            for name in ("../outside", "Stuff!", "stuff", "...", "a" * 100):
                names = {"one": {"name": "Stuff"}, "two": {"name": name}}
                result = subprocess.run([
                    sys.executable, "-B", str(CLI), "--base-theme", str(root / "theme"),
                    "--install", str(root / "theme"), "--batch",
                ], check=False, input=json.dumps([["simple-icons", str(root), names]]), capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, name)
                self.assertIn("overwrite" if name in ("stuff", "Stuff!") else "folder name", result.stderr)
                self.assertFalse(list(places.glob("folder-*.svg")))

    def test_install_only_replaces_the_same_source_and_checks_the_whole_batch(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            theme = root / "theme"
            places = make_theme(theme)
            for slug in ("a-b:c", "a:b-c", "a:aaa"):
                (root / f"{slug}.svg").write_text(ICON.replace("Example Brand", slug))

            def install(*args):
                return subprocess.run([
                    sys.executable, "-B", str(CLI),
                    "--base-theme", str(theme), "--install", str(theme), "--fixed",
                    "--iconify-cache", str(root), *args,
                ], check=False, capture_output=True, text=True)

            self.assertEqual(install("--select", "a-b:c").returncode, 0)
            icon = places / "folder-extra-iconify-a-b-c.svg"
            original = icon.read_bytes()
            for flags in (["--check"], []):
                result = install(*flags, "--select", "a:aaa", "a:b-c")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(icon.name, result.stderr)
                self.assertEqual(icon.read_bytes(), original)
                self.assertFalse((places / "folder-extra-iconify-a-aaa.svg").exists())
            (root / "a-b:c.svg").write_text(ICON.replace("Example Brand", "Updated"))
            self.assertEqual(install("--select", "a-b:c").returncode, 0)
            self.assertIn("Updated", icon.read_text())
            legacy = BASE.replace("</svg>", "<!-- Papirus Folder Extras | managed --></svg>")
            icon.write_text(legacy)
            self.assertNotEqual(install("--select", "a-b:c").returncode, 0)
            self.assertEqual(icon.read_text(), legacy)

    def test_logo_with_missing_namespace_or_empty_viewbox_uses_valid_dimensions(self):
        for svg in (ICON.replace(' xmlns="http://www.w3.org/2000/svg"', ''),
                    ICON.replace('viewBox="0 0 24 24"', 'viewBox="-29 -29 0 0" width="24" height="24"')):
            with self.subTest(svg=svg):
                mark = ET.fromstring(generate.external_mark(svg.encode()))
                self.assertIsNotNone(mark.find(".//" + generate.tag("path")))
                self.assertIn("scale(0.75 0.75)", mark[0].get("transform"))
        with self.assertRaises(ValueError):
            generate.external_mark(b'<svg viewBox="0 0 8 8"><script/></svg>')

    def test_fixed_output_can_still_use_an_unrecognised_base(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            places = make_theme(root / "base")
            (places / "folder.svg").write_text(BASE.replace("style=", "data-style="))
            (root / "example.svg").write_text(ICON)
            result = subprocess.run([
                sys.executable, "-B", str(CLI), "--base-theme", str(root / "base"),
                "--output", str(root / "out"), "--custom-icons", str(root), "--select", "example", "--fixed",
            ], check=False, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("data-style", (root / "out/48x48/places/folder-extra-custom-example.svg").read_text())

    def test_saving_flat_mx_palette_keeps_face_and_tab_distinct(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            places = make_theme(root / "base")
            (places / "folder.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48"><g>'
                '<path fill="#dddddd" d="M4 4H44V36H4Z"/>'
                '<path fill="#dddddd" d="M4 14H44V42H4Z"/></g></svg>')
            result = subprocess.run([
                sys.executable, "-B", str(CLI),
                "--base-theme", str(root / "base"), "--save-theme", str(root / "saved"),
                "--theme-name", "Saved", "--select", "--palette", "#abcdef", "#987654", "#ffffff",
            ], check=False, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            svg = ET.parse(root / "saved/48x48/places/folder.svg").getroot()
            self.assertEqual([node.get("fill") for node in svg[0]], ["#987654", "#abcdef"])

    def test_saving_a_second_theme_recolours_the_first_themes_custom_emblem(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            stock = root / "stock"
            places = make_theme(stock)
            (places / "folder-documents.svg").write_text(BASE.replace(
                "</svg>", '<path style="fill:#1d344f" d="M20 20h10v10H20Z"/></svg>'
            ))
            base = stock
            for name, ink in (("First", "#ff6600"), ("Second", "#35af97")):
                theme = root / name
                result = subprocess.run([
                    sys.executable, "-B", str(CLI), "--base-theme", str(base),
                    "--save-theme", str(theme), "--theme-name", name,
                    "--palette", "#215766", "#153c44", ink, "--select",
                ], check=False, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                document = ET.parse(theme / "48x48" / "places" / "folder-documents.svg").getroot()
                self.assertEqual(document[-1].get("style"), f"fill:{ink}")
                base = theme

    def test_custom_palette_installs_without_touching_the_existing_folder(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            theme = root / "theme"
            places = make_theme(theme)
            source = root / "icons"
            source.mkdir()
            (source / "example.svg").write_text(ICON)
            existing = places / "folder-original.svg"
            existing.write_text(BASE)
            result = subprocess.run([
                sys.executable, "-B", str(CLI),
                "--base-theme", str(theme), "--install", str(theme),
                "--simple-icons", str(source), "--palette", "#112233", "#445566", "#FFEEDD",
            ], check=False, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["names"], ["folder-extra-example"])
            svg = ET.parse(places / "folder-extra-example.svg").getroot()
            self.assertEqual([shape.get("style") for shape in svg[:3]],
                             ["fill:#445566", "fill:#e4e4e4", "fill:#112233"])
            self.assertEqual(svg.find(".//" + generate.tag("g") + "[@fill]").get("fill"), "#FFEEDD")
            self.assertEqual((places / "folder.svg").read_text(), BASE)
            self.assertEqual(existing.read_text(), BASE)

    def test_add_catalogue_svgs_to_registered_places_sizes(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            base = root / "base"
            make_theme(base)
            theme = root / "target"
            places = make_theme(theme)
            (theme / "index.theme").write_text(
                "[Icon Theme]\nName=Test\nDirectories=48x48/places,scalable/places\n"
                "ScaledDirectories=48x48@2x/places\n"
                "[48x48/places]\nSize=48\n[48x48@2x/places]\nSize=48\nScale=2\n"
                "[scalable/places]\nSize=48\nType=Scalable\n"
            )
            (theme / "48x48@2x").symlink_to("48x48", target_is_directory=True)
            dashboard = root / "svg"
            dashboard.mkdir()
            (dashboard / "test-service.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 4 40 20">'
                '<path fill="#e04030" d="M-2 4h40v20H-2Z"/></svg>'
            )
            iconify = root / "icons.json"
            iconify.write_text(json.dumps({"prefix": "test", "width": 32, "height": 16,
                "icons": {"gauge": {"body": '<path fill="currentColor" d="M0 0h32v16H0Z"/>'}}}))
            for flag, source, filename, paint in (
                ("--dashboard-icons", dashboard, "folder-extra-dashboard-test-service.svg", "#e04030"),
                ("--iconify", iconify, "folder-extra-iconify-test-gauge.svg", "#FFFFFF"),
            ):
                result = subprocess.run([
                    sys.executable, "-B", str(CLI), "--fixed",
                    "--base-theme", str(base), "--install", str(theme), flag, str(source),
                ], check=False, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(paint, (places / filename).read_text())
                self.assertTrue((theme / "scalable/places" / filename).is_file())
                self.assertEqual(json.loads(result.stdout)["files"], 4)

    def test_install_adds_missing_places_to_an_overlay_only_after_preflight(self):
        from papirus_folder_extras import installation

        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            theme = root / "Fedora"
            places = make_theme(theme)
            index = theme / "index.theme"
            original = (b"[Icon Theme]\r\n# keep\r\nInherits=Papirus-Dark\r\n"
                        b"Directories=16x16/actions,48x48/places\r\n[16x16/actions]\r\nSize=16\r\n"
                        b"[48x48/places]\r\nSize=48\r\n")
            index.write_bytes(original)
            (root / "sample.svg").write_text(ICON)
            small = theme / "16x16/places/folder-extra-custom-sample.svg"
            args = [sys.executable, "-B", str(CLI), "--base-theme", str(theme), "--install", str(theme),
                    "--custom-icons", str(root)]
            subprocess.run([*args, "--check"], check=True, capture_output=True)
            self.assertEqual(index.read_bytes(), original)
            self.assertFalse(small.parent.exists())
            small.parent.mkdir(parents=True)
            small.write_text("stock")
            self.assertNotEqual(subprocess.run(args, check=False, capture_output=True).returncode, 0)
            self.assertEqual(index.read_bytes(), original)
            self.assertFalse((places / small.name).exists())
            self.assertEqual(small.read_text(), "stock")
            small.unlink()
            subprocess.run(args, check=True, capture_output=True)
            self.assertIn("16x16", installation.install_folders(theme))
            self.assertIn("#dfdfdf", small.read_text())
            self.assertIn(b"# keep\r\n", index.read_bytes())
            self.assertIn("16x16/actions", installation.theme_index(theme)["Icon Theme"]["Directories"])
            updated = index.read_bytes()
            subprocess.run(args, check=True, capture_output=True)
            self.assertEqual(index.read_bytes(), updated)
