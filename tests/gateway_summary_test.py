from gateway.storage import GatewayStatsStore
import tempfile
from pathlib import Path

temp_dir = tempfile.TemporaryDirectory()
store = GatewayStatsStore(
    str(Path(temp_dir.name) / "test.db")
)

store.record_request(
    route="default",
    model="qwen3.5:4b",
    status="success",
    prompt_tokens=100,
    completion_tokens=50,
    total_tokens=150,
)

store.record_request(
    route="default",
    model="qwen3.5:4b",
    status="error",
    error="Connection refused",
)

store.record_request(
    route="fast",
    model="qwen3.5:4b",
    status="rejected",
)

summary = store.get_summary()

print("Summary:", summary)

assert summary["totals"]["requests"] == 3
assert summary["totals"]["successful_requests"] == 1
assert summary["totals"]["errors"] == 1
assert summary["totals"]["rejected_requests"] == 1
assert summary["totals"]["total_tokens"] == 150

assert len(summary["by_model"]) == 1
assert summary["by_model"][0]["model"] == "qwen3.5:4b"
assert summary["by_model"][0]["requests"] == 3

assert len(summary["by_route"]) == 2

routes = {
    item["route"]: item
    for item in summary["by_route"]
}

assert routes["default"]["requests"] == 2
assert routes["default"]["total_tokens"] == 150

assert routes["fast"]["requests"] == 1
assert routes["fast"]["total_tokens"] == 0

print("Gateway summary test passed")