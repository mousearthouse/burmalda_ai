from core.agent import Agent
from tools.registry import ToolRegistry


class FakeClient:
    def __init__(self):
        self.calls = 0

    def chat(
        self,
        messages,
        tools=None,
        route=None,
        request_budget=None,
    ):
        self.calls += 1
        self.last_request_budget = request_budget

        return {
            "role": "assistant",
            "content": "Тестовый ответ",
        }

    def get_last_request_stats(self):
        return {
            "total_tokens": 60,
        }


client = FakeClient()
registry = ToolRegistry()

agent = Agent(
    client=client,
    registry=registry,
    conversation_budget=100,
)

# Первый запрос
response = agent.run("Привет")

assert response == "Тестовый ответ"
assert agent.conversation_tokens == 60

assert client.last_request_budget == 100

# Второй запрос превысит бюджет, но завершится.
response = agent.run("Как дела?")

assert client.last_request_budget == 40

assert response == "Тестовый ответ"
assert agent.conversation_tokens == 120

# Следующий запрос должен быть заблокирован.
try:
    agent.run("Ещё вопрос")

except RuntimeError as error:
    print("Expected error:", error)

else:
    raise AssertionError("Conversation budget was not enforced")

assert client.calls == 2

# Сброс должен позволить начать новый диалог.
agent.reset()

assert agent.conversation_tokens == 0

response = agent.run("Начинаем новый разговор")

assert response == "Тестовый ответ"
assert agent.conversation_tokens == 60

print("Agent conversation budget test passed")