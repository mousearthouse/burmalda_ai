import tempfile
from pathlib import Path

from gateway.client import LLMClient
from gateway.storage import GatewayStatsStore


with tempfile.TemporaryDirectory() as temp_dir:
    db_path = Path(temp_dir) / "rejected.db"
    store = GatewayStatsStore(str(db_path))

    client = LLMClient(
        token_budget=100,
        stats_store=store,
    )

    client.stats["total_tokens"] = 100

    try:
        client.chat(
            messages=[
                {"role": "user", "content": "Привет"}
            ]
        )
    except RuntimeError as error:
        print("Expected error:", error)

    requests = store.get_recent_requests()

    print("Stored requests:", requests)

    assert len(requests) == 1
    assert requests[0]["status"] == "rejected"

    print("Rejected storage test passed")