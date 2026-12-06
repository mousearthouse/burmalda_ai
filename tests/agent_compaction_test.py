import unittest
from unittest.mock import Mock

from core.agent import Agent


class AgentCompactionTest(unittest.TestCase):
    def setUp(self):
        self.client = Mock()

        self.client.chat.return_value = {
            "role": "assistant",
            "content": "Пользователь интересуется погодой в Москве.",
        }

        self.client.get_last_request_stats.return_value = {
            "total_tokens": 100,
        }

        self.agent = Agent(
            client=self.client,
            registry=Mock(),
            recent_messages_to_keep=2,
        )

        self.agent.messages.extend([
            {
                "role": "user",
                "content": "Какая погода в Москве?",
            },
            {
                "role": "assistant",
                "content": "В Москве облачно.",
            },
            {
                "role": "user",
                "content": "А какая температура?",
            },
            {
                "role": "assistant",
                "content": "Около 5 градусов.",
            },
            {
                "role": "user",
                "content": "Спасибо!",
            },
        ])

    def test_compacts_old_completed_turns(self):
        result = self.agent.compact_history()

        self.assertTrue(result)

        self.assertEqual(self.agent.messages[0]["role"], "system")

        self.assertIn(
            "Пользователь интересуется погодой",
            self.agent.messages[1]["content"],
        )

        # Последний незавершённый ход сохранён.
        self.assertEqual(
            self.agent.messages[-1]["content"],
            "Спасибо!",
        )

        # Сводка создаётся через LLM Gateway.
        self.client.chat.assert_called_once()

        # Агент больше не считает собственный накопительный бюджет.
        self.assertNotIn(
            "conversation_tokens",
            vars(self.agent),
        )

    def test_does_not_compact_when_history_is_too_short(self):
        self.agent.messages = [
            self.agent.messages[0],
            {
                "role": "user",
                "content": "Привет!",
            },
        ]

        result = self.agent.compact_history()

        self.assertFalse(result)
        self.client.chat.assert_not_called()

    def test_does_not_split_tool_call_cycle(self):
        self.agent.messages = [
            self.agent.messages[0],
            {
                "role": "user",
                "content": "Какая погода?",
            },
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "function": {
                            "name": "get_weather",
                            "arguments": {"city": "Москва"},
                        }
                    }
                ],
            },
            {
                "role": "tool",
                "tool_name": "get_weather",
                "content": '{"temperature": 5}',
            },
            {
                "role": "assistant",
                "content": "В Москве 5 градусов.",
            },
            {
                "role": "user",
                "content": "Спасибо!",
            },
        ]

        turns = self.agent._group_messages_into_turns(
            self.agent.messages
        )

        self.assertEqual(len(turns), 2)
        self.assertTrue(turns[0]["complete"])
        self.assertEqual(len(turns[0]["messages"]), 4)
        self.assertFalse(turns[1]["complete"])


if __name__ == "__main__":
    unittest.main()