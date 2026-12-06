import unittest

from gateway.client import LLMClient
from tools.registry import ToolRegistry
from core.agent import Agent
import tempfile
from pathlib import Path


class AgentCompactionIntegrationTest(unittest.TestCase):

    def setUp(self):
        self.workspace = Path("workspace/.test_compaction_workspace").resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)

        self.client = LLMClient(
            model_routes={
                "default": "qwen3.5:4b",
            },
            context_window_tokens=8192,
            max_completion_tokens=2048,
        )

        self.registry = ToolRegistry()

        self.agent = Agent(
            client=self.client,
            registry=self.registry,
            model_route="default",
            workspace=str(self.workspace),
            compaction_threshold=0.25,
            recent_messages_to_keep=2,
        )

    def test_agent_remembers_information_after_compaction(self):
        first_response = self.agent.run(
            "Запомни для нашего разговора: мой любимый цвет — бирюзовый. "
            "Ответь коротко."
        )

        print("\nFirst response:", first_response)

        # Проверяем, что в истории действительно есть исходная информация.
        self.assertTrue(
            any(
                "бирюзовый" in message.get("content", "")
                for message in self.agent.messages
            )
        )

        # Добавим достаточно сообщений, чтобы приблизиться к порогу.
        for i in range(5):
            self.agent.run(
                f"Расскажи коротко интересный факт номер {i + 1}."
            )

        print("\nMessages before compaction:", len(self.agent.messages))

        # Сохраняем статистику Gateway до compaction.
        tokens_before = self.client.stats["total_tokens"]
        requests_before = self.client.stats["successful_requests"]

        compacted = self.agent.compact_history()

        self.assertTrue(compacted)

        # Compaction должен выполнить дополнительный запрос к Gateway.
        self.assertGreater(
            self.client.stats["successful_requests"],
            requests_before,
        )

        # Токены на создание сводки должны попасть в общий бюджет.
        self.assertGreater(
            self.client.stats["total_tokens"],
            tokens_before,
        )

        print("Messages after compaction:", len(self.agent.messages))
        print("Tokens used for compaction:", self.client.stats["total_tokens"] - tokens_before)

        print("Messages after compaction:", len(self.agent.messages))

        answer = self.agent.run(
            "Какой мой любимый цвет?"
        )

        print("\nAnswer after compaction:", answer)

        self.assertIn("бирюз", answer.lower())

    def tearDown(self):
        import shutil
        shutil.rmtree(self.workspace, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()