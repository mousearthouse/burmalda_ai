from gateway.client import LLMClient

client = LLMClient(
    token_budget=30000,
    max_completion_tokens=2048,
)

client.stats["total_tokens"] = 29000

remaining_budget = (
    client.token_budget - client.stats["total_tokens"]
)

completion_limit = min(
    client.max_completion_tokens,
    remaining_budget,
)

assert completion_limit == 1000

print("Completion limit:", completion_limit)