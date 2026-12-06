import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from gateway.client import LLMClient
from gateway.storage import GatewayStatsStore


def fake_response():
    response = {
        "message": {
            "role": "assistant",
            "content": "ok",
        },
        "prompt_eval_count": 10,
        "eval_count": 20,
        "total_duration": 1,
        "load_duration": 1,
        "eval_duration": 1,
    }
    return io.BytesIO(json.dumps(response).encode())


with tempfile.TemporaryDirectory() as temp_dir:
    db_path = Path(temp_dir) / "stats.db"
    store = GatewayStatsStore(str(db_path))

    client = LLMClient(
        token_budget=1000,
        max_completion_tokens=2048,
        stats_store=store,
    )

    messages = [
        {"role": "user", "content": "Привет"}
    ]

    captured_payload = {}

    def fake_urlopen(request, timeout=None):
        captured_payload.update(json.loads(request.data))
        return fake_response()

    with patch("gateway.client.urlopen", side_effect=fake_urlopen):
        client.chat(
            messages=messages,
            request_budget=100,
        )

    estimated_prompt = client.estimate_request_tokens(messages)

    expected_limit = client.calculate_completion_limit(
        estimated_prompt_tokens=estimated_prompt,
        remaining_budget=100,
    )

    actual_limit = captured_payload["options"]["num_predict"]

    print("Expected completion limit:", expected_limit)
    print("Actual completion limit:", actual_limit)

    assert actual_limit == expected_limit

    calls = 0

    def unexpected_urlopen(request, timeout=None):
        nonlocal_calls[0] += 1
        return fake_response()

    nonlocal_calls = [0]

    try:
        with patch("gateway.client.urlopen", side_effect=unexpected_urlopen):
            client.chat(
                messages=messages,
                request_budget=1,
            )
    except RuntimeError as error:
        print("Expected error:", error)
    else:
        raise AssertionError("Request should have been rejected")

    assert nonlocal_calls[0] == 0

print("Gateway request budget test passed")
