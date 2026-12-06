import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.skills import get_skill, load_skills
from core.skills import load_user_skills


class SkillsTest(unittest.TestCase):
    def test_handles_workspace_without_skills(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("core.skills.WORKSPACE", Path(directory)):
                self.assertEqual(load_user_skills(), [])
                self.assertIsNone(get_skill("unknown"))


if __name__ == "__main__":
    unittest.main()
