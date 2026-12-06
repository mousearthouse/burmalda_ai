
from unittest.mock import patch, MagicMock

from gateway.client import LLMClient


client = LLMClient(
    model_routes={
        "default": "qwen3.5:4b",
        "test": "another-model",
    }
)

# Проверяем конфигурацию маршрутов
assert client.model_routes["default"] == "qwen3.5:4b"
assert client.model_routes["test"] == "another-model"

# Подменяем HTTP-запрос, чтобы не обращаться к Ollama
mock_response = MagicMock()
mock_response.read.return_value = b"""
{
    "message": {
        "role": "assistant",
        "content": "Test response"
    },
    "prompt_eval_count": 10,
    "eval_count": 5
}
"""

mock_response.__enter__.return_value = mock_response

with patch("gateway.client.urlopen", return_value=mock_response) as mock_urlopen:
    result = client.chat(
        messages=[{"role": "user", "content": "Привет"}],
        route="test",
    )

    assert result["content"] == "Test response"

    # Проверяем модель в отправленном HTTP-запросе
    request = mock_urlopen.call_args.args[0]
    import json
    payload = json.loads(request.data.decode("utf-8"))

    assert payload["model"] == "another-model"

# Проверяем неизвестный маршрут
try:
    client.chat(
        messages=[{"role": "user", "content": "Привет"}],
        route="unknown",
    )
except ValueError as error:
    print("Expected error:", error)
else:
    raise AssertionError("Unknown route should raise ValueError")

print("Gateway routing test passed")
