import json
import unittest
from unittest.mock import patch

from tools.github import get_github_repository


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class GithubToolTest(unittest.TestCase):
    @patch("tools.github.urlopen")
    def test_returns_repository_summary(self, mocked_urlopen):
        mocked_urlopen.return_value = FakeResponse({
            "full_name": "openai/openai-python",
            "description": "The OpenAI Python library",
            "stargazers_count": 100,
            "forks_count": 20,
            "language": "Python",
            "open_issues_count": 3,
            "default_branch": "main",
            "html_url": "https://github.com/openai/openai-python",
            "updated_at": "2026-01-01T00:00:00Z",
        })

        result = get_github_repository("openai", "openai-python")

        self.assertEqual(result["name"], "openai/openai-python")
        self.assertEqual(result["stars"], 100)
        mocked_urlopen.assert_called_once()

    def test_rejects_combined_repository_path(self):
        with self.assertRaises(ValueError):
            get_github_repository("openai/openai", "python")


if __name__ == "__main__":
    unittest.main()