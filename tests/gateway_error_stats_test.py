from gateway.client import LLMClient

client = LLMClient(
    base_url="http://localhost:1",
)

try:
    client.chat(
        messages=[
            {
                "role": "user",
                "content": "Привет",
            }
        ]
    )
except RuntimeError as error:
    print("Expected error:", error)

print("Stats:", client.get_stats())

assert client.stats["requests"] == 1
assert client.stats["successful_requests"] == 0
assert client.stats["errors"] == 1
assert client.stats["rejected_requests"] == 0

print("All assertions passed")