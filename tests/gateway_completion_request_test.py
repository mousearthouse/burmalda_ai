from gateway.client import LLMClient

client = LLMClient(
    token_budget=30000,
    max_completion_tokens=2048,
)

client.stats["total_tokens"] = 29000

response = client.chat(
    messages=[
        {
            "role": "user",
            "content": "Ответь одним словом: привет",
        }
    ]
)

print("Model response:", response.get("content"))
print("Request stats:", client.get_last_request_stats())