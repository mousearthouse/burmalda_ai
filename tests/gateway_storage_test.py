import tempfile
from pathlib import Path

from gateway.storage import GatewayStatsStore


with tempfile.TemporaryDirectory() as temp_dir:
    db_path = Path(temp_dir) / "test_stats.db"

    store = GatewayStatsStore(str(db_path))

    store.record_request(
        route="default",
        model="qwen3.5:4b",
        status="success",
        prompt_tokens=18,
        completion_tokens=4,
        total_tokens=22,
    )

    store.record_request(
        route="default",
        model="qwen3.5:4b",
        status="error",
        error="Connection refused",
    )

    requests = store.get_recent_requests()

    print("Stored requests:", requests)

    assert len(requests) == 2
    assert requests[0]["status"] == "error"
    assert requests[1]["status"] == "success"
    assert requests[1]["total_tokens"] == 22

    # Создаём новое подключение к той же базе.
    # Записи должны сохраниться.
    new_store = GatewayStatsStore(str(db_path))
    saved_requests = new_store.get_recent_requests()

    assert len(saved_requests) == 2

    print("Persistence test passed")
