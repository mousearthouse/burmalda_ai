from gateway.client import LLMClient

client = LLMClient()

messages = [
    {
        "role": "user",
        "content": "Привет! Расскажи, что ты умеешь.",
    }
]

estimate = client.estimate_prompt_tokens(messages)

print("Estimated prompt tokens:", estimate)

assert estimate > 0