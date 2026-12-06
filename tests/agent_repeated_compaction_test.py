import unittest
from unittest.mock import Mock

from core.agent import Agent


class AgentRepeatedCompactionTest(unittest.TestCase):
    def setUp(self):
        self.client = Mock()

        self.client.chat.side_effect = [
            {
                "role": "assistant",
                "content": "Сводка первой части диалога.",
            },
            {
                "role": "assistant",
                "content": "Сводка второй части диалога.",
            },
        ]

        self.registry = Mock()

        self.agent = Agent(
            client=self.client,
            registry=self.registry,
            recent_messages_to_keep=2,
        )

        # Создаём четыре завершённых хода.
        for i in range(1, 5):
            self.agent.messages.extend([
                {
                    "role": "user",
                    "content": f"Важный факт {i}",
                },
                {
                    "role": "assistant",
                    "content": f"Ответ {i}",
                },
            ])

    def test_compacts_history_multiple_times(self):
        # Первое сжатие.
        before_first = len(self.agent.messages)

        result = self.agent.compact_history()

        after_first = len(self.agent.messages)

        self.assertTrue(result)
        self.assertLess(after_first, before_first)

        self.assertIn(
            "Сводка первой части диалога.",
            self.agent.messages[1]["content"],
        )

        # Добавляем ещё два завершённых хода.
        for i in range(5, 7):
            self.agent.messages.extend([
                {
                    "role": "user",
                    "content": f"Важный факт {i}",
                },
                {
                    "role": "assistant",
                    "content": f"Ответ {i}",
                },
            ])

        # Второе сжатие.
        before_second = len(self.agent.messages)

        result = self.agent.compact_history()

        after_second = len(self.agent.messages)

        self.assertTrue(result)
        self.assertLess(after_second, before_second)

        self.assertIn(
            "Сводка второй части диалога.",
            self.agent.messages[1]["content"],
        )

        # Для каждого сжатия был отдельный запрос к модели.
        self.assertEqual(self.client.chat.call_count, 2)


if __name__ == "__main__":
    unittest.main()