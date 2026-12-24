def by_id(items):
    return {item["id"]: item for item in items}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_targets_are_unknown_before_the_first_check(client):
    targets = client.get("/api/targets").json()
    assert {t["status"] for t in targets} == {"unknown"}


def test_check_now_then_targets(client):
    assert client.post("/api/check-now").json() == {"checked": 3}
    targets = by_id(client.get("/api/targets").json())
    assert targets["healthy"]["status"] == "up"
    assert targets["healthy"]["uptime_24h"] == 100.0
    assert targets["broken"]["status"] == "down"
    assert targets["broken"]["error"] == "HTTP 503"
    assert targets["unreachable"]["status"] == "down"
    assert targets["unreachable"]["recent"][0]["ok"] is False


def test_incidents_list_ongoing_failures(client):
    client.post("/api/check-now")
    incidents = client.get("/api/incidents").json()
    assert {i["target_id"] for i in incidents} == {"broken", "unreachable"}
    assert all(i["ongoing"] for i in incidents)


def test_history_and_unknown_target(client):
    client.post("/api/check-now")
    client.post("/api/check-now")
    assert len(client.get("/api/targets/healthy/history").json()) == 2
    assert client.get("/api/targets/nope/history").status_code == 404


def test_history_limit_is_validated(client):
    assert client.get("/api/targets/healthy/history?limit=0").status_code == 422


def test_metrics_are_prometheus_formatted(client):
    client.post("/api/check-now")
    body = client.get("/metrics").text
    assert 'uptime_target_up{target="healthy",url="https://healthy.test"} 1' in body
    assert 'uptime_target_up{target="broken",url="https://broken.test"} 0' in body
    assert "# TYPE uptime_target_latency_ms gauge" in body


def test_dashboard_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Uptime Watch" in response.text


def test_manual_checks_are_rate_limited(settings, transport):
    from fastapi.testclient import TestClient

    from app.main import create_app

    settings.manual_check_cooldown = 60
    with TestClient(create_app(settings, transport=transport)) as c:
        assert c.post("/api/check-now").status_code == 200
        assert c.post("/api/check-now").status_code == 429
