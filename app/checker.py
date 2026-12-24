"""Background HTTP checks against the configured targets."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

import httpx

from .config import Settings, Target
from .db import Store

log = logging.getLogger("uptime-watch")


@dataclass
class CheckResult:
    target: str
    ts: float
    ok: bool
    status_code: int | None
    latency_ms: float | None
    error: str | None


class Checker:
    def __init__(
        self, settings: Settings, store: Store, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.settings = settings
        self.store = store
        self.client = httpx.AsyncClient(
            timeout=settings.timeout_seconds,
            follow_redirects=True,
            transport=transport,
            headers={"User-Agent": "uptime-watch/1.0"},
        )

    async def check_target(self, target: Target) -> CheckResult:
        started = time.perf_counter()
        ts = time.time()
        try:
            response = await self.client.get(target.url)
        except httpx.TimeoutException:
            return CheckResult(target.id, ts, False, None, None, "Timed out")
        except httpx.HTTPError as exc:
            message = f"{type(exc).__name__}: {exc}"[:200]
            return CheckResult(target.id, ts, False, None, None, message)
        latency = round((time.perf_counter() - started) * 1000, 1)
        ok = response.status_code < 400
        error = None if ok else f"HTTP {response.status_code}"
        return CheckResult(target.id, ts, ok, response.status_code, latency, error)

    async def run_once(self) -> int:
        """Check every target concurrently and store the results."""
        results = await asyncio.gather(*(self.check_target(t) for t in self.settings.targets))
        for r in results:
            await asyncio.to_thread(
                self.store.add_check, r.target, r.ts, r.ok, r.status_code, r.latency_ms, r.error
            )
        return len(results)

    async def run_forever(self) -> None:
        cutoff_days = self.settings.retention_days
        while True:
            try:
                await self.run_once()
                await asyncio.to_thread(self.store.prune, time.time() - cutoff_days * 86400)
            except Exception:  # keep the loop alive whatever happens
                log.exception("Check cycle failed")
            await asyncio.sleep(self.settings.interval_seconds)

    async def aclose(self) -> None:
        await self.client.aclose()
