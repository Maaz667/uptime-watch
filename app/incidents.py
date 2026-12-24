"""Turn a stream of check results into incidents (runs of failed checks)."""

from __future__ import annotations


def compute_incidents(checks: list[dict], now: float) -> list[dict]:
    """Group consecutive failed checks into incidents.

    `checks` must be sorted oldest-first. An incident starts at the first failed
    check and ends at the next successful one; if there is none, it is ongoing.
    """
    incidents: list[dict] = []
    current: dict | None = None
    for check in checks:
        if not check["ok"]:
            if current is None:
                current = {
                    "started_at": check["ts"],
                    "ended_at": None,
                    "failed_checks": 0,
                    "last_error": None,
                }
            current["failed_checks"] += 1
            current["last_error"] = check.get("error") or f"HTTP {check.get('status_code')}"
        elif current is not None:
            current["ended_at"] = check["ts"]
            incidents.append(_finish(current, now))
            current = None
    if current is not None:
        incidents.append(_finish(current, now))
    return incidents


def _finish(incident: dict, now: float) -> dict:
    end = incident["ended_at"] if incident["ended_at"] is not None else now
    incident["ongoing"] = incident["ended_at"] is None
    incident["duration_s"] = max(0.0, round(end - incident["started_at"], 1))
    return incident
