from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from pydantic import BaseModel

from codetour.scan import ParseCache


class Entry(BaseModel):
    symbols: list[str]
    lines: int


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_round_trips_and_counts_hits_and_misses(tmp_path: Path) -> None:
    cache = ParseCache(tmp_path, "parse-v1")
    key = digest("a")
    assert cache.get(key, Entry) is None
    cache.put(key, Entry(symbols=["f", "g"], lines=3))
    assert cache.get(key, Entry) == Entry(symbols=["f", "g"], lines=3)
    assert (cache.hits, cache.misses) == (1, 1)


def test_namespaces_isolate_schema_versions(tmp_path: Path) -> None:
    key = digest("a")
    ParseCache(tmp_path, "parse-v1").put(key, Entry(symbols=[], lines=1))
    assert ParseCache(tmp_path, "parse-v2").get(key, Entry) is None


def test_corrupt_and_schema_mismatched_entries_are_misses(tmp_path: Path) -> None:
    cache = ParseCache(tmp_path, "parse-v1")
    key = digest("a")
    cache.put(key, Entry(symbols=[], lines=1))
    entry = next(tmp_path.rglob("*.json"))
    entry.write_text("{not json", encoding="utf-8")
    assert cache.get(key, Entry) is None
    entry.write_text('{"symbols": "nope", "lines": 1}', encoding="utf-8")
    assert cache.get(key, Entry) is None


def test_put_overwrites_and_leaves_no_temp_files(tmp_path: Path) -> None:
    cache = ParseCache(tmp_path, "parse-v1")
    key = digest("a")
    cache.put(key, Entry(symbols=["old"], lines=1))
    cache.put(key, Entry(symbols=["new"], lines=2))
    assert cache.get(key, Entry) == Entry(symbols=["new"], lines=2)
    assert not list(tmp_path.rglob("*.tmp"))


def test_unwritable_location_is_not_fatal(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    cache = ParseCache(blocker, "parse-v1")  # a file where a directory is needed
    cache.put(digest("a"), Entry(symbols=[], lines=1))
    assert cache.get(digest("a"), Entry) is None


def test_clear_removes_entries(tmp_path: Path) -> None:
    cache = ParseCache(tmp_path, "parse-v1")
    for text in ("a", "b", "c"):
        cache.put(digest(text), Entry(symbols=[], lines=1))
    assert cache.clear() == 3
    assert cache.get(digest("a"), Entry) is None
    assert ParseCache(tmp_path / "none", "parse-v1").clear() == 0


@pytest.mark.parametrize("bad", ["", "../x", "ABC", "short", "g" * 64])
def test_rejects_malformed_hashes(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError, match="content hash"):
        ParseCache(tmp_path, "parse-v1").get(bad, Entry)


@pytest.mark.parametrize("bad", ["", "../up", "Has Space", "-lead"])
def test_rejects_malformed_namespaces(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError, match="namespace"):
        ParseCache(tmp_path, bad)
