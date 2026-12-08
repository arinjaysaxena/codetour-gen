from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.export import tour_to_codetour, write_codetour
from codetour.pipeline import analyse, tell_tour
from codetour.plan import Tour

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"
SCHEMA = json.loads((Path(__file__).parent / "schemas" / "codetour.schema.json").read_text())
REPOS = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())


def _tour(name: str) -> Tour:
    tour, _ = tell_tour(analyse(FIXTURES / name, use_git=False))
    return tour


@pytest.mark.parametrize("name", REPOS)
def test_validates_against_codetour_schema(name: str) -> None:
    jsonschema.validate(tour_to_codetour(_tour(name)), SCHEMA)


@pytest.mark.parametrize("name", REPOS)
def test_one_step_per_stop_pointing_at_existing_lines(name: str) -> None:
    tour = _tour(name)
    steps = tour_to_codetour(tour)["steps"]
    assert len(steps) == len(tour.stops)
    for step, stop in zip(steps, tour.stops, strict=True):
        assert step["file"] == stop.path
        lines = (FIXTURES / name / stop.path).read_text(encoding="utf-8").splitlines()
        assert 1 <= step["line"] <= len(lines)
        if "selection" in step:
            assert step["selection"]["end"]["line"] <= len(lines) + 1


def test_chapter_summary_only_on_first_step_of_chapter() -> None:
    tour = _tour("fastapi-service")
    steps = tour_to_codetour(tour)["steps"]
    headings = [s for s in steps if s["description"].startswith("## ")]
    assert len(headings) <= len(tour.chapters)


def test_output_is_deterministic(tmp_path: Path) -> None:
    tour = _tour("go-cli")
    first = write_codetour(tour, tmp_path / "a").read_text(encoding="utf-8")
    second = write_codetour(tour, tmp_path / "b").read_text(encoding="utf-8")
    assert first == second
    assert first.endswith("\n")


def test_export_command_writes_tours_directory(tmp_path: Path) -> None:
    out = tmp_path / ".tours"
    result = CliRunner().invoke(
        app, ["export", str(FIXTURES / "rust-axum"), "-o", str(out), "--no-cache"]
    )
    assert result.exit_code == 0, result.output
    jsonschema.validate(json.loads((out / "overview.tour").read_text(encoding="utf-8")), SCHEMA)


def test_export_rejects_missing_directory(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["export", str(tmp_path / "nope")])
    assert result.exit_code == 2
