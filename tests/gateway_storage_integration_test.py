import tempfile
from pathlib import Path

from gateway.client import LLMClient
from gateway.storage import GatewayStatsStore


with tempfile.TemporaryDirectory() as temp_dir:
    db_path = Path(temp_dir) / "integration.db"

    store = GatewayStatsStore(str(db_path))

    client = LLMClient(
        stats_store=store,
    )

    response = client.chat(
        messages=[
            {
                "role": "user",
                "content": "Ответь одним словом: привет",
            }
        ]
    )

    print("Response:", response.get("content"))

    requests = store.get_recent_requests()

    print("Stored requests:", requests)

    assert len(requests) == 1
    assert requests[0]["status"] == "success"
    assert requests[0]["model"] == "qwen3.5:4b"

    print("Integration test passed")