import json

import pytest

from app.config import Settings, build_targets, load_targets


def test_ids_are_unique_and_url_safe():
    targets = build_targets(
        [
            {"name": "My Site!", "url": "https://a.test"},
            {"name": "my site", "url": "https://b.test"},
        ]
    )
    assert [t.id for t in targets] == ["my-site", "my-site-2"]


@pytest.mark.parametrize(
    "bad", [{"name": "", "url": "https://a.test"}, {"name": "x", "url": "ftp://a"}]
)
def test_invalid_targets_are_rejected(bad):
    with pytest.raises(ValueError):
        build_targets([bad])


def test_targets_load_from_file(tmp_path):
    path = tmp_path / "targets.json"
    path.write_text(json.dumps([{"name": "Mine", "url": "https://mine.test"}]))
    assert [t.name for t in load_targets(str(path))] == ["Mine"]


def test_missing_file_falls_back_to_demo_targets(tmp_path):
    assert len(load_targets(str(tmp_path / "nope.json"))) >= 1


def test_settings_read_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("TARGETS_FILE", str(tmp_path / "none.json"))
    monkeypatch.setenv("CHECK_INTERVAL_SECONDS", "12")
    monkeypatch.setenv("CHECKER_ENABLED", "0")
    s = Settings.from_env()
    assert s.interval_seconds == 12
    assert s.checker_enabled is False
