import json
from gateway.client import LLMClient


client = LLMClient(token_budget=30000)

test_cases = [
    [
        {"role": "user", "content": "Привет!"},
    ],
    [
        {"role": "system", "content": "Ты — Бурмалда."},
        {"role": "user", "content": "Какая погода сегодня в Москве?"},
    ],
    [
        {"role": "user", "content": "Какая погода в Москве?"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "function": {
                        "name": "get_weather",
                        "arguments": {"city": "Москва"},
                    }
                }
            ],
        },
        {
            "role": "tool",
            "content": '{"city": "Москва", "temperature": 5}',
        },
    ],
]

for index, messages in enumerate(test_cases, start=1):
    count = client.estimate_prompt_tokens(messages)
    print(f"Test {index}: {count} tokens")

    assert isinstance(count, int)
    assert count > 0

print("Gateway tokenizer test passed")


messages = [
    {"role": "user", "content": "Привет!"},
]

estimated = client.estimate_prompt_tokens(messages)

text = json.dumps(messages, ensure_ascii=False)
expected = len(client.tokenizer.encode(text).ids)

assert estimated == expected

print("Tokenizer integration test passed")