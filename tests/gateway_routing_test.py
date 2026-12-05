from gateway.client import LLMClient

client = LLMClient(
    model_routes={
        "default": "qwen3.5:4b",
        "test": "qwen3.5:4b",
    }
)

assert client.model_routes["default"] == "qwen3.5:4b"
assert client.model_routes["test"] == "qwen3.5:4b"

try:
    client.chat(
        messages=[{"role": "user", "content": "Привет"}],
        route="unknown",
    )
except ValueError as error:
    print("Expected error:", error)