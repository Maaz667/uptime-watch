"""FastAPI application: JSON API, Prometheus metrics and the static dashboard."""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles

from .checker import Checker
from .config import Settings
from .db import Store
from .incidents import compute_incidents

STATIC_DIR = Path(__file__).parent / "static"
DAY = 86400


def create_app(
    settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store = Store(settings.db_path)
        checker = Checker(settings, store, transport=transport)
        app.state.store = store
        app.state.checker = checker
        app.state.last_manual_check = 0.0
        task = asyncio.create_task(checker.run_forever()) if settings.checker_enabled else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            await checker.aclose()
            store.close()

    app = FastAPI(title="Uptime Watch", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings

    def get_target(target_id: str):
        for t in settings.targets:
            if t.id == target_id:
                return t
        raise HTTPException(status_code=404, detail="Unknown target")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/targets")
    def list_targets() -> list[dict]:
        store: Store = app.state.store
        now = time.time()
        out = []
        for t in settings.targets:
            recent = store.recent(t.id, 40)
            latest = recent[-1] if recent else None
            out.append(
                {
                    "id": t.id,
                    "name": t.name,
                    "url": t.url,
                    "status": "unknown" if latest is None else ("up" if latest["ok"] else "down"),
                    "status_code": latest["status_code"] if latest else None,
                    "latency_ms": latest["latency_ms"] if latest else None,
                    "error": latest["error"] if latest else None,
                    "last_checked": _iso(latest["ts"]) if latest else None,
                    "uptime_24h": store.uptime_since(t.id, now - DAY),
                    "recent": recent,
                }
            )
        return out

    @app.get("/api/targets/{target_id}/history")
    def history(target_id: str, limit: int = Query(100, ge=1, le=1000)) -> list[dict]:
        get_target(target_id)
        return app.state.store.recent(target_id, limit)

    @app.get("/api/incidents")
    def incidents(limit: int = Query(20, ge=1, le=200)) -> list[dict]:
        store: Store = app.state.store
        now = time.time()
        found: list[dict] = []
        for t in settings.targets:
            checks = store.since(t.id, now - settings.retention_days * DAY)
            for inc in compute_incidents(checks, now):
                found.append({"target_id": t.id, "target_name": t.name, **inc})
        found.sort(key=lambda i: i["started_at"], reverse=True)
        return found[:limit]

    @app.post("/api/check-now")
    async def check_now() -> dict:
        now = time.monotonic()
        if now - app.state.last_manual_check < settings.manual_check_cooldown:
            raise HTTPException(status_code=429, detail="Please wait a few seconds")
        app.state.last_manual_check = now
        return {"checked": await app.state.checker.run_once()}

    @app.get("/metrics")
    def metrics() -> Response:
        """Prometheus text exposition format."""
        store: Store = app.state.store
        lines = [
            "# HELP uptime_target_up 1 if the most recent check succeeded, else 0.",
            "# TYPE uptime_target_up gauge",
        ]
        latency_lines = [
            "# HELP uptime_target_latency_ms Latency of the most recent successful check.",
            "# TYPE uptime_target_latency_ms gauge",
        ]
        for t in settings.targets:
            recent = store.recent(t.id, 1)
            if not recent:
                continue
            labels = f'target="{_esc(t.id)}",url="{_esc(t.url)}"'
            lines.append(f"uptime_target_up{{{labels}}} {1 if recent[0]['ok'] else 0}")
            if recent[0]["latency_ms"] is not None:
                latency_lines.append(
                    f"uptime_target_latency_ms{{{labels}}} {recent[0]['latency_ms']}"
                )
        body = "\n".join(lines + latency_lines) + "\n"
        return Response(body, media_type="text/plain; version=0.0.4")

    # Mounted last so the API routes above take precedence.
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).isoformat()


def _esc(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
