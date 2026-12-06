import unittest
from unittest.mock import Mock, patch

from core.agent import Agent


class AgentAutoCompactionTest(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.context_window_tokens = 8192
        self.client.estimate_request_tokens.return_value = 7000

        self.registry = Mock()
        self.registry.get_definitions.return_value = []

        self.agent = Agent(
            client=self.client,
            registry=self.registry,
            compaction_threshold=0.75,
        )

    def test_compaction_threshold(self):
        self.assertTrue(
            self.agent._should_compact_history([])
        )

    def test_no_compaction_below_threshold(self):
        self.client.estimate_request_tokens.return_value = 5000

        self.assertFalse(
            self.agent._should_compact_history([])
        )

    def test_uses_tools_in_token_estimation(self):
        tools = [{"type": "function", "function": {"name": "test"}}]

        self.agent._should_compact_history(tools)

        self.client.estimate_request_tokens.assert_called_once_with(
            self.agent.messages,
            tools,
        )


if __name__ == "__main__":
    unittest.main()