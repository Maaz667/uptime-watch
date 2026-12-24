import asyncio

from app.checker import Checker
from app.db import Store


def run_checks(settings, transport):
    store = Store(settings.db_path)
    checker = Checker(settings, store, transport=transport)

    async def go():
        try:
            return await checker.run_once()
        finally:
            await checker.aclose()

    return store, asyncio.run(go())


def test_run_once_stores_one_result_per_target(settings, transport):
    store, count = run_checks(settings, transport)
    assert count == 3
    healthy = store.recent("healthy")[0]
    assert healthy["ok"] is True and healthy["status_code"] == 200
    assert healthy["latency_ms"] is not None


def test_http_error_status_counts_as_down(settings, transport):
    store, _ = run_checks(settings, transport)
    broken = store.recent("broken")[0]
    assert broken["ok"] is False
    assert broken["error"] == "HTTP 503"


def test_network_error_is_recorded_without_latency(settings, transport):
    store, _ = run_checks(settings, transport)
    unreachable = store.recent("unreachable")[0]
    assert unreachable["ok"] is False
    assert unreachable["latency_ms"] is None
    assert "ConnectError" in unreachable["error"]


def test_uptime_percentage_and_pruning(settings, transport):
    store = Store(":memory:")
    store.add_check("a", 100.0, True, 200, 5.0, None)
    store.add_check("a", 200.0, False, 500, 5.0, "HTTP 500")
    assert store.uptime_since("a", 0) == 50.0
    assert store.uptime_since("missing", 0) is None
    assert store.prune(150.0) == 1
    assert [c["ts"] for c in store.since("a", 0)] == [200.0]
