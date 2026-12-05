from gateway.client import LLMClient

client = LLMClient()

response = client.chat(
    messages=[
        {
            "role": "user",
            "content": "Ответь одним словом: привет",
        }
    ]
)

print("Response:", response.get("content"))
print("Stats:", client.get_stats())

assert client.stats["requests"] == 1
assert client.stats["successful_requests"] == 1
assert client.stats["errors"] == 0
assert client.stats["rejected_requests"] == 0

print("All assertions passed")