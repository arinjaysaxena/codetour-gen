from __future__ import annotations

import json
from pathlib import Path

import pytest

from codetour.narrate import NarrationCache, narrate_tour
from codetour.narrate.client import ChatError
from codetour.pipeline import Analysis, analyse, build_tour, tell_tour
from codetour.plan import Tour
from tests.narrate.test_narrator import SHOP, FakeClient, reply


class NamedClient(FakeClient):
    def __init__(self, model: str, replies: list[str | Exception]) -> None:
        super().__init__(replies)
        self.model = model
        self.base_url = "http://m.test/v1"


@pytest.fixture
def analysis(tmp_path: Path) -> Analysis:
    root = tmp_path / "shop"
    for rel, text in SHOP.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return analyse(root, use_git=False, workers=1)


@pytest.fixture
def planned(analysis: Analysis) -> Tour:
    return build_tour(analysis)


def _narrate(
    analysis: Analysis, planned: Tour, client: FakeClient, cache: NarrationCache | None
) -> tuple[Tour, int, int]:
    tour, report = narrate_tour(planned, analysis.code, analysis.read, client, cache)
    return tour, report.cached_stops, len(client.calls)


def test_second_run_asks_the_model_nothing(
    analysis: Analysis, planned: Tour, tmp_path: Path
) -> None:
    cache = NarrationCache(tmp_path / "c", "m")
    first, cached, calls = _narrate(analysis, planned, FakeClient([]), cache)
    assert (cached, calls) == (0, len(first.stops))
    second_client = FakeClient([ChatError("must not be called")] * 20)
    second, cached, calls = _narrate(
        analysis, planned, second_client, NarrationCache(tmp_path / "c", "m")
    )
    assert calls == 0
    assert cached == len(second.stops)
    assert second == first


def test_edited_code_misses_only_where_the_prompt_changed(
    analysis: Analysis, tmp_path: Path
) -> None:
    cache = NarrationCache(tmp_path / "c", "m")
    first_planned = build_tour(analysis)
    _narrate(analysis, first_planned, FakeClient([]), cache)

    checkout = analysis.root / "app" / "checkout.py"
    checkout.write_text(
        checkout.read_text(encoding="utf-8").replace('"empty"', '"no items"'), encoding="utf-8"
    )
    changed = analyse(analysis.root, use_git=False, workers=1)
    client = FakeClient([])
    tour, cached, calls = _narrate(changed, build_tour(changed), client, cache)
    assert calls == 1
    assert cached == len(tour.stops) - 1
    assert "no items" in client.calls[0][1]


def test_a_different_model_does_not_share_entries(
    analysis: Analysis, planned: Tour, tmp_path: Path
) -> None:
    _narrate(analysis, planned, FakeClient([]), NarrationCache(tmp_path / "c", "model-a"))
    _, cached, calls = _narrate(
        analysis, planned, FakeClient([]), NarrationCache(tmp_path / "c", "model-b")
    )
    assert cached == 0
    assert calls == len(planned.stops)


def test_malformed_replies_are_never_cached(
    analysis: Analysis, planned: Tour, tmp_path: Path
) -> None:
    cache = NarrationCache(tmp_path / "c", "m")
    _narrate(analysis, planned, FakeClient(["nope", "still nope"]), cache)
    # The first stop fell back to a template, so it is asked again. The second stop's prompt quotes
    # the first stop's summary, which is now model-written, so it is asked again too; later stops
    # see unchanged summaries and come from the cache.
    client = FakeClient([])
    tour, cached, calls = _narrate(analysis, planned, client, cache)
    assert calls == 2
    assert cached == len(planned.stops) - 2
    assert all(s.narration and s.narration.source == "model" for s in tour.stops)


def test_cached_replies_are_grounded_again(
    analysis: Analysis, planned: Tour, tmp_path: Path
) -> None:
    cache = NarrationCache(tmp_path / "c", "m")
    bad = reply("`run_order` begins. `StripeClient.charge` bills the card.")
    _narrate(analysis, planned, FakeClient([bad] * 8), cache)
    tour, cached, _ = _narrate(analysis, planned, FakeClient([ChatError("no")] * 8), cache)
    assert cached == len(tour.stops)
    for stop in tour.stops:
        assert stop.narration is not None
        assert "StripeClient" not in stop.narration.summary


def test_corrupt_entries_are_misses(analysis: Analysis, planned: Tour, tmp_path: Path) -> None:
    cache = NarrationCache(tmp_path / "c", "m")
    _narrate(analysis, planned, FakeClient([]), cache)
    for entry in (tmp_path / "c").rglob("*.json"):
        entry.write_text("{not json", encoding="utf-8")
    _, cached, calls = _narrate(
        analysis, planned, FakeClient([]), NarrationCache(tmp_path / "c", "m")
    )
    assert cached == 0
    assert calls == len(planned.stops)


def test_cached_reply_that_no_longer_parses_is_asked_again(
    analysis: Analysis, planned: Tour, tmp_path: Path
) -> None:
    cache = NarrationCache(tmp_path / "c", "m")
    _narrate(analysis, planned, FakeClient([]), cache)
    for entry in (tmp_path / "c").rglob("*.json"):
        entry.write_text(json.dumps({"reply": "garbage"}), encoding="utf-8")
    _, cached, calls = _narrate(analysis, planned, FakeClient([]), cache)
    assert cached == 0
    assert calls == len(planned.stops)


def test_tell_tour_uses_cache_dir_only_with_a_client(analysis: Analysis, tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    tell_tour(analysis, client=None, cache_dir=cache_dir)
    assert not cache_dir.exists()
    first = NamedClient("m1", [])
    tell_tour(analysis, client=first, cache_dir=cache_dir)
    again = NamedClient("m1", [ChatError("no")] * 8)
    _, report = tell_tour(analysis, client=again, cache_dir=cache_dir)
    assert again.calls == []
    assert report.cached_stops == report.model_stops > 0
