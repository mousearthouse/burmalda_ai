import unittest

from gateway.client import LLMClient


class GatewayContextWindowTest(unittest.TestCase):
    def setUp(self):
        self.client = LLMClient(
            context_window_tokens=8192,
            context_safety_margin=256,
            max_completion_tokens=2048,
        )

    def test_uses_max_completion_limit_when_context_is_available(self):
        result = self.client.calculate_completion_limit(
            estimated_prompt_tokens=1000,
            remaining_budget=30000,
        )

        self.assertEqual(result, 2048)

    def test_reduces_completion_limit_near_context_limit(self):
        result = self.client.calculate_completion_limit(
            estimated_prompt_tokens=7000,
            remaining_budget=30000,
        )

        self.assertEqual(result, 936)

    def test_returns_zero_when_context_is_exhausted(self):
        result = self.client.calculate_completion_limit(
            estimated_prompt_tokens=8000,
            remaining_budget=30000,
        )

        self.assertEqual(result, 0)

    def test_respects_remaining_conversation_budget(self):
        result = self.client.calculate_completion_limit(
            estimated_prompt_tokens=1000,
            remaining_budget=1500,
        )

        self.assertEqual(result, 500)


if __name__ == "__main__":
    unittest.main()