import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.filesystem import list_directory, read_file, write_file


class FilesystemTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        workspace_patch = patch("tools.filesystem.WORKSPACE", self.workspace)
        workspace_patch.start()
        self.addCleanup(workspace_patch.stop)

    def test_lists_root_and_nested_catalogue(self):
        (self.workspace / "documents").mkdir()
        (self.workspace / "documents" / "notes.txt").touch()
        (self.workspace / "root.txt").touch()

        self.assertEqual(list_directory(), [
            {"name": "documents", "type": "directory"},
            {"name": "root.txt", "type": "file"},
        ])
        self.assertEqual(list_directory("documents"), [{"name": "notes.txt", "type": "file"}])

    def test_writes_and_reads_text_without_overwriting(self):
        path = "documents/notes.txt"
        content = "Мои заметки"

        result = write_file(path, content)
        self.assertEqual(result["bytes_written"], len(content.encode("utf-8")))
        self.assertEqual(read_file(path), content)
        with self.assertRaises(FileExistsError):
            write_file(path, "Новый текст")
        self.assertEqual(read_file(path), content)

    def test_read_requires_a_file(self):
        with self.assertRaises(FileNotFoundError):
            read_file("missing.txt")
        (self.workspace / "documents").mkdir()
        with self.assertRaises(IsADirectoryError):
            read_file("documents")

    def test_rejects_paths_outside_workspace(self):
        with self.assertRaises(PermissionError):
            list_directory("..")
        with self.assertRaises(PermissionError):
            read_file("../outside.txt")
        with self.assertRaises(PermissionError):
            write_file("../outside.txt", "Запрещено")


if __name__ == "__main__":
    unittest.main()
