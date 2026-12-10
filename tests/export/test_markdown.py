from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.export import tour_to_markdown, write_markdown
from codetour.pipeline import analyse, tell_tour
from codetour.plan import Tour

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"
REPOS = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())


def _tour(name: str) -> Tour:
    tour, _ = tell_tour(analyse(FIXTURES / name, use_git=False))
    return tour


@pytest.mark.parametrize("name", REPOS)
def test_every_chapter_and_stop_appears(name: str) -> None:
    tour = _tour(name)
    text = tour_to_markdown(tour, FIXTURES / name)
    assert text.startswith(f"# {tour.repo}: a guided tour\n")
    for number, chapter in enumerate(tour.chapters, start=1):
        assert f"## {number}. {chapter.title}\n" in text
    for stop in tour.stops:
        assert f"### {stop.number}. `{stop.name}`" in text
        assert f"`{stop.path}:{stop.start_line}-{stop.end_line}`" in text


@pytest.mark.parametrize("name", REPOS)
def test_code_blocks_quote_real_source_lines(name: str) -> None:
    tour = _tour(name)
    text = tour_to_markdown(tour, FIXTURES / name)
    for stop in tour.stops:
        lines = (FIXTURES / name / stop.path).read_text(encoding="utf-8").splitlines()
        first = stop.shown[0]
        header = lines[first.start - 1]
        assert header in text


def test_code_fences_are_balanced_and_tagged() -> None:
    text = tour_to_markdown(_tour("fastapi-service"), FIXTURES / "fastapi-service")
    assert text.count("\n```python\n") > 0
    assert text.count("```") % 2 == 0


def test_missing_source_is_reported_not_fatal(tmp_path: Path) -> None:
    tour = _tour("go-cli")
    text = tour_to_markdown(tour, tmp_path)
    assert "_Source not available for this file._" in text


def test_fence_grows_past_backticks_in_code(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    (repo / "main.py").write_text(
        'def main():\n    return "```"\n\n\nif __name__ == "__main__":\n    main()\n',
        encoding="utf-8",
    )
    tour, _ = tell_tour(analyse(repo, use_git=False))
    text = tour_to_markdown(tour, repo)
    assert "````python\n" in text


def test_output_is_deterministic_and_ends_with_newline(tmp_path: Path) -> None:
    tour = _tour("rust-axum")
    a = write_markdown(tour, FIXTURES / "rust-axum", tmp_path / "a" / "TOUR.md")
    b = write_markdown(tour, FIXTURES / "rust-axum", tmp_path / "b" / "TOUR.md")
    assert a.read_text(encoding="utf-8") == b.read_text(encoding="utf-8")
    assert a.read_text(encoding="utf-8").endswith("\n")


def test_markdown_command_writes_file_and_prints_to_stdout(tmp_path: Path) -> None:
    out = tmp_path / "docs" / "TOUR.md"
    runner = CliRunner()
    result = runner.invoke(
        app, ["markdown", str(FIXTURES / "go-cli"), "-o", str(out), "--no-cache"]
    )
    assert result.exit_code == 0, result.output
    assert "# " in out.read_text(encoding="utf-8")
    to_stdout = runner.invoke(app, ["markdown", str(FIXTURES / "go-cli"), "--no-cache"])
    assert to_stdout.exit_code == 0
    assert to_stdout.stdout == out.read_text(encoding="utf-8")


def test_markdown_command_rejects_missing_directory(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["markdown", str(tmp_path / "nope")])
    assert result.exit_code == 2
