from gateway.client import LLMClient

client = LLMClient(
    token_budget=100,
)

client.stats["total_tokens"] = 95

try:
    client.chat(
        messages=[
            {
                "role": "user",
                "content": "Привет! Расскажи, что ты умеешь.",
            }
        ]
    )
except RuntimeError as error:
    print("Expected error:", error)
else:
    raise AssertionError("Expected budget error")