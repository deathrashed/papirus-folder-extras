import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_generate import BASE, make_theme

from papirus_folder_extras import artwork, installation


class ManagementTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.theme = Path(scratch.name)
        first = make_theme(self.theme)
        other = self.theme / "scalable/places"
        other.mkdir(parents=True)
        self.files = [directory / "folder-demo.svg" for directory in (first, other)]
        mark = '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48"><path d="M15 20h18v18H15Z"/></svg>'
        for file in self.files:
            file.write_text(artwork.render(BASE, mark, "#fff", False, source="custom-icons:demo"))
        self.selected = installation.installed_icons(self.theme)

    def test_rename_duplicate_and_remove_across_all_sizes(self):
        installation.change_icons(self.theme, self.selected, name="Work & Play", duplicate=True)
        copies = [file.with_name("folder-work-play.svg") for file in self.files]
        for original, copy in zip(self.files, copies):
            self.assertEqual(installation.managed_info(copy), ("custom-icons:demo", "Work & Play"))
            self.assertTrue(original.is_file())
        installation.change_icons(self.theme, self.selected, name="Personal")
        for file in self.files:
            self.assertFalse(file.exists())
            self.assertEqual(installation.managed_info(file.with_name("folder-personal.svg")),
                             ("custom-icons:demo", "Personal"))
        installation.change_icons(self.theme, installation.installed_icons(self.theme), remove=True)
        self.assertFalse(installation.installed_icons(self.theme))
        self.assertEqual((self.files[0].parent / "folder.svg").read_text(), BASE)

    def test_conflict_or_changed_ownership_protects_the_whole_set(self):
        old = self.files[0].read_bytes()
        conflict = self.files[1].with_name("folder-new.svg")
        conflict.write_text(BASE)
        for name in ("New", "../elsewhere", "Demo!"):
            with self.assertRaises(ValueError):
                installation.change_icons(self.theme, self.selected, name=name, duplicate=True)
        self.assertEqual(conflict.read_text(), BASE)
        self.assertFalse(self.files[0].with_name("folder-new.svg").exists())
        self.files[1].write_text(BASE)
        with self.assertRaises(ValueError):
            installation.change_icons(self.theme, self.selected, remove=True)
        self.files[1].unlink()
        self.files[1].symlink_to(self.files[0])
        with self.assertRaises(ValueError):
            installation.change_icons(self.theme, self.selected, name="Another")
        self.assertEqual(self.files[0].read_bytes(), old)
        self.assertTrue(self.files[1].is_symlink())

    def test_failed_second_write_rolls_back_first(self):
        import os
        original_link = os.link
        def fail_second(source, target):
            if target.parent == self.files[1].parent:
                raise OSError("write failed")
            original_link(source, target)

        with patch("os.link", side_effect=fail_second), self.assertRaises(OSError):
            installation.change_icons(self.theme, self.selected, name="Renamed")
        self.assertEqual(installation.installed_icons(self.theme), self.selected)
        for path in self.files:
            self.assertTrue(path.exists())
            self.assertFalse(path.with_name("folder-renamed.svg").exists())
