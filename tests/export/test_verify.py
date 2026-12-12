from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.export import verify_tour_file, write_codetour
from codetour.pipeline import analyse, tell_tour

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"
REPOS = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())
runner = CliRunner()


def _repo_with_tour(tmp_path: Path, name: str) -> Path:
    repo = tmp_path / name
    shutil.copytree(FIXTURES / name, repo)
    tour, _ = tell_tour(analyse(repo, use_git=False))
    write_codetour(tour, repo / ".tours")
    return repo


@pytest.mark.parametrize("name", REPOS)
def test_a_fresh_tour_verifies_clean(tmp_path: Path, name: str) -> None:
    repo = _repo_with_tour(tmp_path, name)
    steps, problems = verify_tour_file(repo / ".tours" / "overview.tour", repo)
    assert steps > 0
    assert problems == []


def _first_step_file(repo: Path) -> str:
    data = json.loads((repo / ".tours" / "overview.tour").read_text(encoding="utf-8"))
    return str(data["steps"][0]["file"])


def test_a_deleted_file_is_reported(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "fastapi-service")
    (repo / _first_step_file(repo)).unlink()
    _, problems = verify_tour_file(repo / ".tours" / "overview.tour", repo)
    assert problems
    assert problems[0].step == 1
    assert "no longer exists" in problems[0].message


def test_a_truncated_file_is_reported(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "fastapi-service")
    (repo / _first_step_file(repo)).write_text("x = 1\n", encoding="utf-8")
    _, problems = verify_tour_file(repo / ".tours" / "overview.tour", repo)
    assert any("1 lines" in p.message or "has 1 lines" in p.message for p in problems)


def test_moved_code_is_reported(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "fastapi-service")
    data = json.loads((repo / ".tours" / "overview.tour").read_text(encoding="utf-8"))
    for file in {step["file"] for step in data["steps"]}:
        target = repo / file
        lines = target.read_text(encoding="utf-8").splitlines()
        target.write_text("\n".join("# removed" for _ in lines) + "\n", encoding="utf-8")
    _, problems = verify_tour_file(repo / ".tours" / "overview.tour", repo)
    assert any("code has moved" in p.message for p in problems)


def test_a_path_escaping_the_repository_is_reported(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (tmp_path / "secret.txt").write_text("x\n", encoding="utf-8")
    tour = repo / "a.tour"
    tour.write_text(
        json.dumps({"title": "t", "steps": [{"file": "../secret.txt", "line": 1}]}),
        encoding="utf-8",
    )
    _, problems = verify_tour_file(tour, repo)
    assert "outside the repository" in problems[0].message


def test_malformed_tour_files_are_reported(tmp_path: Path) -> None:
    bad = tmp_path / "bad.tour"
    bad.write_text("{not json", encoding="utf-8")
    _, problems = verify_tour_file(bad, tmp_path)
    assert "cannot be read as JSON" in problems[0].message
    empty = tmp_path / "empty.tour"
    empty.write_text("{}", encoding="utf-8")
    _, problems = verify_tour_file(empty, tmp_path)
    assert "no 'steps' list" in problems[0].message


def test_cli_exit_codes_and_json(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    ok = runner.invoke(app, ["verify", str(repo)])
    assert ok.exit_code == 0
    assert "all steps are current" in ok.output

    (repo / _first_step_file(repo)).unlink()
    bad = runner.invoke(app, ["verify", str(repo), "--json"])
    assert bad.exit_code == 1
    payload = json.loads(bad.output)
    assert payload["problems"][0]["step"] == 1

    single = runner.invoke(app, ["verify", str(repo / ".tours" / "overview.tour")])
    assert single.exit_code == 1
    assert "no longer exists" in single.output


def test_cli_without_tours_or_directory_is_a_usage_error(tmp_path: Path) -> None:
    assert runner.invoke(app, ["verify", str(tmp_path)]).exit_code == 2
    assert runner.invoke(app, ["verify", str(tmp_path / "nope")]).exit_code == 2
