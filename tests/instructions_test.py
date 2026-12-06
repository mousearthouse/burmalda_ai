import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.instructions import load_instructions


class InstructionsTest(unittest.TestCase):
    def test_loads_instructions_from_root_to_current_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            (workspace / "projects" / "python").mkdir(parents=True)
            fixtures = [
                (Path("AGENTS.md"), "Общие инструкции"),
                (Path("projects/AGENTS.md"), "Инструкции проектов"),
                (Path("projects/python/AGENTS.md"), "Инструкции Python-проекта"),
            ]
            for path, content in fixtures:
                (workspace / path).write_text(content, encoding="utf-8")

            expected = [{"path": str(path), "content": content} for path, content in fixtures]
            with patch("core.instructions.WORKSPACE", workspace):
                self.assertEqual(load_instructions("projects/python"), expected)
                self.assertEqual(load_instructions(), expected[:1])

    def test_rejects_paths_outside_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("core.instructions.WORKSPACE", Path(directory)):
                with self.assertRaises(PermissionError):
                    load_instructions("..")


if __name__ == "__main__":
    unittest.main()
