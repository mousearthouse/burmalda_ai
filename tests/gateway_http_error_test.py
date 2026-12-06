import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from io import BytesIO

from gateway.client import LLMClient


class GatewayHTTPErrorTest(unittest.TestCase):

    def test_http_error_is_saved(self):
        store = Mock()

        client = LLMClient(stats_store=store)

        error = HTTPError(
            url="http://localhost:11434/api/chat",
            code=500,
            msg="Internal Server Error",
            hdrs=None,
            fp=BytesIO(b'{"error": "model failed"}'),
        )

        with patch(
            "gateway.client.urlopen",
            side_effect=error,
        ):
            with self.assertRaises(RuntimeError):
                client.chat(
                    messages=[
                        {"role": "user", "content": "Привет"}
                    ]
                )

        self.assertEqual(client.stats["errors"], 1)

        store.record_request.assert_called_once()

        call_kwargs = store.record_request.call_args.kwargs

        self.assertEqual(call_kwargs["status"], "error")
        self.assertEqual(call_kwargs["route"], "default")
        self.assertIn("HTTP 500", call_kwargs["error"])

        print("Gateway HTTP error test passed")


if __name__ == "__main__":
    unittest.main()