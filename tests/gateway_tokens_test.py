from gateway.client import LLMClient


client = LLMClient(token_budget=100)

client.stats["total_tokens"] = 100

try:
    client.chat(messages=[{"role": "user", "content": "Привет"}])

except RuntimeError as error:
    print("Expected error:", error)