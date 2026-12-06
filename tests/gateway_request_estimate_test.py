import unittest

from gateway.client import LLMClient


class GatewayRequestEstimateTest(unittest.TestCase):
    def setUp(self):
        self.client = LLMClient()

    def test_estimates_messages_without_tools(self):
        messages = [
            {"role": "user", "content": "Привет!"}
        ]

        expected = len(
            self.client.tokenizer.encode(
                '{"messages": [{"role": "user", "content": "Привет!"}]}'
            ).ids
        )

        self.assertEqual(
            self.client.estimate_request_tokens(messages),
            expected,
        )

    def test_tools_increase_request_token_count(self):
        messages = [
            {"role": "user", "content": "Какая погода в Москве?"}
        ]

        tools = [
            {
                "type": "function",
                "function": {
                    "name": "get_weather",
                    "description": "Получить текущую погоду в городе",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "city": {"type": "string"}
                        },
                        "required": ["city"],
                    },
                },
            }
        ]

        without_tools = self.client.estimate_request_tokens(messages)
        with_tools = self.client.estimate_request_tokens(messages, tools)

        self.assertGreater(with_tools, without_tools)


if __name__ == "__main__":
    unittest.main()