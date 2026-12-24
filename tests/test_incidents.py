from app.incidents import compute_incidents


def check(ts, ok, error=None, status_code=200):
    return {"ts": ts, "ok": ok, "error": error, "status_code": status_code, "latency_ms": 10.0}


def test_no_failures_means_no_incidents():
    assert compute_incidents([check(1, True), check(2, True)], now=10) == []


def test_resolved_incident_has_duration():
    checks = [
        check(0, True),
        check(10, False, "HTTP 503"),
        check(20, False, "HTTP 503"),
        check(30, True),
    ]
    [incident] = compute_incidents(checks, now=100)
    assert incident["started_at"] == 10
    assert incident["ended_at"] == 30
    assert incident["duration_s"] == 20
    assert incident["failed_checks"] == 2
    assert incident["last_error"] == "HTTP 503"
    assert incident["ongoing"] is False


def test_ongoing_incident_runs_until_now():
    checks = [check(0, True), check(10, False, "Timed out")]
    [incident] = compute_incidents(checks, now=70)
    assert incident["ongoing"] is True
    assert incident["ended_at"] is None
    assert incident["duration_s"] == 60


def test_two_separate_incidents():
    checks = [check(0, False, "a"), check(5, True), check(10, False, "b"), check(15, True)]
    assert [i["last_error"] for i in compute_incidents(checks, now=20)] == ["a", "b"]


def test_failure_without_error_text_falls_back_to_status_code():
    [incident] = compute_incidents([check(0, False, None, status_code=500)], now=1)
    assert incident["last_error"] == "HTTP 500"
