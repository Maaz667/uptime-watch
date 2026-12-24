"""SQLite storage for check results."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS checks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target      TEXT    NOT NULL,
    ts          REAL    NOT NULL,
    ok          INTEGER NOT NULL,
    status_code INTEGER,
    latency_ms  REAL,
    error       TEXT
);
CREATE INDEX IF NOT EXISTS idx_checks_target_ts ON checks (target, ts);
"""


class Store:
    """Thin wrapper around one SQLite connection, guarded by a lock."""

    def __init__(self, path: str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def add_check(
        self,
        target: str,
        ts: float,
        ok: bool,
        status_code: int | None,
        latency_ms: float | None,
        error: str | None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO checks (target, ts, ok, status_code, latency_ms, error) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (target, ts, int(ok), status_code, latency_ms, error),
            )
            self._conn.commit()

    def recent(self, target: str, limit: int = 40) -> list[dict]:
        """The newest `limit` checks for a target, returned oldest-first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, ok, status_code, latency_ms, error FROM checks "
                "WHERE target = ? ORDER BY ts DESC LIMIT ?",
                (target, limit),
            ).fetchall()
        return [_row(r) for r in reversed(rows)]

    def since(self, target: str, since_ts: float) -> list[dict]:
        """Every check for a target at or after `since_ts`, oldest-first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, ok, status_code, latency_ms, error FROM checks "
                "WHERE target = ? AND ts >= ? ORDER BY ts ASC",
                (target, since_ts),
            ).fetchall()
        return [_row(r) for r in rows]

    def uptime_since(self, target: str, since_ts: float) -> float | None:
        """Percentage of successful checks since `since_ts`, or None if there are none."""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n, SUM(ok) AS up FROM checks WHERE target = ? AND ts >= ?",
                (target, since_ts),
            ).fetchone()
        if not row["n"]:
            return None
        return round(100.0 * row["up"] / row["n"], 2)

    def prune(self, older_than_ts: float) -> int:
        with self._lock:
            cur = self._conn.execute("DELETE FROM checks WHERE ts < ?", (older_than_ts,))
            self._conn.commit()
            return cur.rowcount


def _row(r: sqlite3.Row) -> dict:
    return {
        "ts": r["ts"],
        "ok": bool(r["ok"]),
        "status_code": r["status_code"],
        "latency_ms": r["latency_ms"],
        "error": r["error"],
    }
