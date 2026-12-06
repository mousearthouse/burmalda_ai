
from core.agent import Agent
from tools.registry import ToolRegistry


class FakeClient:
    def __init__(self):
        self.calls = 0
        self.request_budgets = []
        self.context_window_tokens = 8192

    def get_last_request_stats(self):
        return {
            "prompt_tokens": 40,
            "completion_tokens": 20,
            "total_tokens": 60,
        }

    def estimate_request_tokens(self, messages, tools=None):
        return 100

    def chat(
        self,
        messages,
        tools=None,
        route=None,
        request_budget=None,
    ):
        self.calls += 1
        self.request_budgets.append(request_budget)

        return {
            "role": "assistant",
            "content": "Тестовый ответ",
        }


client = FakeClient()
registry = ToolRegistry()

agent = Agent(
    client=client,
    registry=registry,
)

# Первый запрос
response = agent.run("Привет")

assert response == "Тестовый ответ"

# Второй запрос
response = agent.run("Как дела?")

assert response == "Тестовый ответ"

# Оба запроса должны пройти через клиент.
assert client.calls == 2

# Агент не должен самостоятельно выделять бюджет запросов.
assert client.request_budgets == [None, None]

# У агента больше нет собственного счётчика бюджета.
assert not hasattr(agent, "conversation_tokens")
assert not hasattr(agent, "conversation_budget")

print("Agent gateway budget test passed")
