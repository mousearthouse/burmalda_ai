from gateway.client import LLMClient

client = LLMClient(token_budget=100)

# Имитируем отказ из-за бюджета.
client.stats["total_tokens"] = 100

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
assert client.stats["rejected_requests"] == 1
assert client.stats["errors"] == 0

print("All assertions passed")