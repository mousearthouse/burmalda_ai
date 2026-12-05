import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from main import main


class McpTest(unittest.TestCase):
    def test_cli_passes_mcp_tool_result_back_to_gateway(self):
        echo_script = Path(__file__).resolve().parents[1] / "examples" / "mcp" / "echo.py"
        tool_name = "mcp_demo__echo"

        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "mcp.json"
            config.write_text(json.dumps({
                "mcpServers": {
                    "demo": {"command": sys.executable, "args": [str(echo_script)]},
                },
            }), encoding="utf-8")

            def model_response(request, timeout):
                payload = json.loads(request.data)
                last_message = payload["messages"][-1]
                if last_message["role"] == "user":
                    functions = {item["function"]["name"] for item in payload["tools"]}
                    self.assertIn(tool_name, functions)
                    self.assertIn("read_file", functions)
                    reply = {
                        "role": "assistant",
                        "tool_calls": [{"function": {
                            "name": tool_name,
                            "arguments": {"text": "проверка"},
                        }}],
                    }
                else:
                    self.assertEqual(last_message["role"], "tool")
                    self.assertEqual(last_message["tool_name"], tool_name)
                    result = json.loads(last_message["content"])
                    text = result["content"][0]["text"]
                    self.assertEqual(text, "MCP echo: проверка")
                    reply = {"role": "assistant", "content": f"Ответ сервера: {text}"}
                return io.BytesIO(json.dumps({"message": reply}).encode("utf-8"))

            output = io.StringIO()
            with (
                patch("gateway.client.GatewayStatsStore", return_value=Mock()),
                patch("gateway.client.urlopen", side_effect=model_response) as gateway,
                patch("builtins.input", side_effect=["Проверь MCP", "выход"]),
                redirect_stdout(output),
            ):
                main(config)

            self.assertEqual(gateway.call_count, 2)
            self.assertIn("Бурмалда: Ответ сервера: MCP echo: проверка", output.getvalue())


if __name__ == "__main__":
    unittest.main()
