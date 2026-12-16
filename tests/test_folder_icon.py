import tempfile
import unittest
from pathlib import Path

from papirus_folder_extras.folder_icon import set_folder_icon


class FolderIconTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.metadata = self.folder / ".directory"

    def test_adds_only_the_icon_inside_the_desktop_entry(self):
        for start, result in (
            ("[Dolphin]\nViewMode=1", "[Dolphin]\nViewMode=1\n[Desktop Entry]\nIcon=folder-demo\n"),
            ("[Desktop Entry]\nName=Team\n[Other]\nIcon=a\n",
             "[Desktop Entry]\nIcon=folder-demo\nName=Team\n[Other]\nIcon=a\n"),
        ):
            with self.subTest(start=start):
                self.metadata.write_text(start)
                set_folder_icon(self.folder, "folder-demo")
                set_folder_icon(self.folder, "folder-demo")
                self.assertEqual(self.metadata.read_text(), result)

    def test_rejects_symlink_metadata_non_directory_and_injected_config(self):
        outside = self.folder / "other"
        outside.write_text("original")
        self.metadata.symlink_to(outside)
        with self.assertRaises(ValueError):
            set_folder_icon(self.folder, "folder-demo")
        self.assertTrue(self.metadata.is_symlink())
        self.assertEqual(outside.read_text(), "original")
        self.metadata.unlink()
        with self.assertRaises(ValueError):
            set_folder_icon(outside, "folder-demo")
        with self.assertRaises(ValueError):
            set_folder_icon(self.folder, "folder-demo\nName=override")
        self.assertFalse(self.metadata.exists())

    def test_existing_empty_folder_override_follows_the_new_icon(self):
        self.metadata.write_text("[Desktop Entry]\nEmptyIcon=old-empty\nIcon=old\n[Other]\nEmptyIcon=keep\n")
        set_folder_icon(self.folder, "folder-demo")
        self.assertEqual(self.metadata.read_text(),
                         "[Desktop Entry]\nEmptyIcon=folder-demo\nIcon=folder-demo\n[Other]\nEmptyIcon=keep\n")
