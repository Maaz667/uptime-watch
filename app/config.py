"""Settings, loaded from environment variables (12-factor style)."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_TARGETS = [
    {"name": "Example", "url": "https://example.com"},
    {"name": "GitHub", "url": "https://github.com"},
    {"name": "Always failing (demo)", "url": "https://httpbin.org/status/503"},
]


@dataclass(frozen=True)
class Target:
    id: str
    name: str
    url: str


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "target"


def build_targets(items: list[dict]) -> list[Target]:
    """Validate raw {"name", "url"} items and give each a unique, URL-safe id."""
    targets: list[Target] = []
    seen: set[str] = set()
    for item in items:
        name = str(item.get("name", "")).strip()
        url = str(item.get("url", "")).strip()
        if not name or not url.startswith(("http://", "https://")):
            raise ValueError(f"Invalid target {item!r}: need a name and an http(s) URL")
        base = slugify(name)
        target_id, n = base, 2
        while target_id in seen:
            target_id = f"{base}-{n}"
            n += 1
        seen.add(target_id)
        targets.append(Target(id=target_id, name=name, url=url))
    if not targets:
        raise ValueError("At least one target is required")
    return targets


def load_targets(path: str | None) -> list[Target]:
    """Read targets from a JSON file, or fall back to the built-in demo list."""
    if path and Path(path).is_file():
        return build_targets(json.loads(Path(path).read_text(encoding="utf-8")))
    return build_targets(DEFAULT_TARGETS)


@dataclass
class Settings:
    targets: list[Target] = field(default_factory=lambda: build_targets(DEFAULT_TARGETS))
    db_path: str = "data/uptime.db"
    interval_seconds: float = 30.0
    timeout_seconds: float = 5.0
    checker_enabled: bool = True
    retention_days: int = 7
    manual_check_cooldown: float = 5.0

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            targets=load_targets(os.getenv("TARGETS_FILE", "targets.json")),
            db_path=os.getenv("DB_PATH", "data/uptime.db"),
            interval_seconds=float(os.getenv("CHECK_INTERVAL_SECONDS", "30")),
            timeout_seconds=float(os.getenv("CHECK_TIMEOUT_SECONDS", "5")),
            checker_enabled=os.getenv("CHECKER_ENABLED", "1") != "0",
            retention_days=int(os.getenv("RETENTION_DAYS", "7")),
        )
