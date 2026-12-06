
from core.agent import Agent
from tools.registry import ToolRegistry


class FakeClient:
    def __init__(self):
        self.calls = 0
        self.context_window_tokens = 8192

    def estimate_request_tokens(self, messages, tools=None):
        return 100

    def chat(self, messages, tools=None, route=None, request_budget=None):
        self.calls += 1
        raise RuntimeError("LLM token budget exceeded")


client = FakeClient()
registry = ToolRegistry()

agent = Agent(
    client=client,
    registry=registry,
)

try:
    agent.run("Привет")

except RuntimeError as error:
    assert str(error) == "LLM token budget exceeded"
    print("Expected error:", error)

else:
    raise AssertionError("Gateway error was not propagated")

assert client.calls == 1

print("Agent gateway error test passed")
