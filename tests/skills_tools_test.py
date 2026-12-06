import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.skills import list_skills, load_skill


class SkillsToolsTest(unittest.TestCase):
    def test_lists_and_loads_a_skill_from_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            skill_file = workspace / "skills" / "weather" / "SKILL.md"
            skill_file.parent.mkdir(parents=True)

            content = "---\nname: weather\ndescription: Тестовый навык погоды\n---\nДемо."
            skill_file.write_text(content, encoding="utf-8")

            with patch("core.skills.WORKSPACE", workspace):
                metadata = {
                    "name": "weather",
                    "description": "Тестовый навык погоды",
                }

                self.assertIn(metadata, list_skills())

                self.assertEqual(
                    load_skill("weather"),
                    {**metadata, "content": content},
                )

                with self.assertRaisesRegex(ValueError, "Unknown skill"):
                    load_skill("unknown")


if __name__ == "__main__":
    unittest.main()