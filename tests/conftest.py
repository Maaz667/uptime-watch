import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, build_targets
from app.main import create_app


def fake_internet(request: httpx.Request) -> httpx.Response:
    """Stands in for the network: one healthy site, one broken, one unreachable."""
    host = request.url.host
    if host == "healthy.test":
        return httpx.Response(200, text="ok")
    if host == "broken.test":
        return httpx.Response(503, text="down")
    raise httpx.ConnectError("connection refused", request=request)


@pytest.fixture
def settings(tmp_path):
    return Settings(
        targets=build_targets(
            [
                {"name": "Healthy", "url": "https://healthy.test"},
                {"name": "Broken", "url": "https://broken.test"},
                {"name": "Unreachable", "url": "https://unreachable.test"},
            ]
        ),
        db_path=str(tmp_path / "test.db"),
        checker_enabled=False,  # tests trigger checks explicitly
        manual_check_cooldown=0,
    )


@pytest.fixture
def transport():
    return httpx.MockTransport(fake_internet)


@pytest.fixture
def client(settings, transport):
    with TestClient(create_app(settings, transport=transport)) as c:
        yield c
