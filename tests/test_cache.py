"""Tests for metadata cache helpers."""

from __future__ import annotations

from glassnode_cli.cache import cache_status, clear_cache, get_cached_value, set_cached_value


def test_set_and_get_cached_value(tmp_path, monkeypatch) -> None:
    """A fresh cache write should be readable."""

    monkeypatch.setenv("HOME", str(tmp_path))
    set_cached_value("metrics", [{"path": "market/mvrv"}])
    value, meta = get_cached_value("metrics", ttl_seconds=60)

    assert meta["found"] is True
    assert meta["stale"] is False
    assert isinstance(value, list)
    assert value[0]["path"] == "market/mvrv"


def test_cache_status_and_clear(tmp_path, monkeypatch) -> None:
    """Status should include cached keys and clear should remove the file."""

    monkeypatch.setenv("HOME", str(tmp_path))
    set_cached_value("assets", [{"symbol": "BTC"}])
    status = cache_status(ttl_seconds=60)
    assert status["exists"] is True
    assert "assets" in status["entries"]

    removed = clear_cache()
    assert removed is True
    assert cache_status(ttl_seconds=60)["exists"] is False
