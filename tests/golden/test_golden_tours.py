"""Golden tours: the exact tour.json for every fixture repository. Regenerate on purpose with
``UPDATE_GOLDEN=1 uv run pytest tests/golden`` and review the diff."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from codetour.pipeline import analyse, tell_tour
from codetour.plan import Depth, Tour

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"
GOLDEN = Path(__file__).parent / "tours"
NAMES = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())


def render(name: str, workers: int | None = 1) -> str:
    analysis = analyse(FIXTURES / name, use_git=False, workers=workers)
    tour, _ = tell_tour(analysis, Depth.STANDARD)
    return json.dumps(tour.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"


def test_there_is_a_golden_tour_for_every_fixture_repository() -> None:
    if os.environ.get("UPDATE_GOLDEN"):
        pytest.skip("regenerating")
    assert sorted(p.stem.removesuffix(".tour") for p in GOLDEN.glob("*.tour.json")) == NAMES


@pytest.mark.parametrize("name", NAMES)
def test_tour_matches_golden(name: str) -> None:
    text = render(name)
    path = GOLDEN / f"{name}.tour.json"
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("name", NAMES)
def test_golden_tour_is_valid_against_the_schema(name: str) -> None:
    tour = Tour.model_validate_json((GOLDEN / f"{name}.tour.json").read_text(encoding="utf-8"))
    assert tour.schema_version == 1
    assert tour.repo == name
    assert all(s.narration is not None for s in tour.stops)


@pytest.mark.parametrize("name", NAMES)
def test_tour_does_not_depend_on_the_number_of_parser_processes(name: str) -> None:
    assert render(name, workers=1) == render(name, workers=2)
