import unittest
from unittest.mock import Mock, patch

from core.agent import Agent


class AgentAutoCompactionIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.context_window_tokens = 8192
        self.client.estimate_request_tokens.return_value = 7000
        self.client.chat.return_value = {
            "role": "assistant",
            "content": "В Москве облачно.",
        }
        self.client.get_last_request_stats.return_value = {
            "total_tokens": 100,
        }

        self.registry = Mock()
        self.registry.get_definitions.return_value = []

        self.agent = Agent(
            client=self.client,
            registry=self.registry,
            compaction_threshold=0.75,
        )

    @patch("core.agent.load_instructions", return_value=[])
    def test_run_compacts_before_chat(self, mock_instructions):
        calls = []

        self.client.estimate_request_tokens.side_effect = [7000, 5000]
        with patch.object(
            self.agent,
            "compact_history",
            side_effect=lambda: calls.append("compact") or True,
        ):
            self.client.chat.side_effect = (
                lambda **kwargs: (
                    calls.append("chat")
                    or {
                        "role": "assistant",
                        "content": "В Москве облачно.",
                    }
                )
            )

            result = self.agent.run("Какая погода в Москве?")

        self.assertEqual(result, "В Москве облачно.")
        self.assertEqual(calls, ["compact", "chat"])

    @patch("core.agent.load_instructions", return_value=[])
    def test_run_stops_if_compaction_fails(self, mock_instructions):
        with patch.object(
            self.agent,
            "compact_history",
            return_value=False,
        ) as mock_compact:
            with self.assertRaises(RuntimeError):
                self.agent.run("Какая погода в Москве?")

        mock_compact.assert_called_once()
        self.client.chat.assert_not_called()

    @patch("core.agent.load_instructions", return_value=[])
    def test_run_stops_if_context_is_still_too_large(
        self,
        mock_instructions,
    ):
        self.client.estimate_request_tokens.return_value = 7000

        with patch.object(
            self.agent,
            "compact_history",
            return_value=True,
        ) as mock_compact:
            with self.assertRaisesRegex(
                RuntimeError,
                "still exceeded after history compaction",
            ):
                self.agent.run("Какая погода в Москве?")

        mock_compact.assert_called_once()
        self.client.chat.assert_not_called()


if __name__ == "__main__":
    unittest.main()
