from __future__ import annotations

import json
import shutil
from pathlib import Path
from xml.etree import ElementTree

import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.export import (
    TourProblem,
    VerifyResult,
    junit_report,
    relocate_tour_file,
    summary_markdown,
    verify_tour_file,
    write_codetour,
)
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


def test_github_flag_prints_error_annotations_on_the_tour_file(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    (repo / _first_step_file(repo)).unlink()
    result = runner.invoke(app, ["verify", str(repo), "--github"])
    assert result.exit_code == 1
    annotations = [line for line in result.output.splitlines() if line.startswith("::error")]
    assert annotations
    assert annotations[0].startswith("::error file=.tours/overview.tour,title=Stale tour::")
    assert "no longer exists" in annotations[0]


def test_github_flag_is_quiet_about_a_clean_tour_and_rejects_json(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    clean = runner.invoke(app, ["verify", str(repo), "--github"])
    assert clean.exit_code == 0
    assert "::error" not in clean.output
    both = runner.invoke(app, ["verify", str(repo), "--github", "--json"])
    assert both.exit_code == 2


def test_annotation_escapes_workflow_command_characters(tmp_path: Path) -> None:
    from codetour.export import TourProblem, github_annotation

    problem = TourProblem("a.tour", 2, "50% off\nsecond", tmp_path / "dir,x" / "a.tour")
    line = github_annotation(problem, tmp_path)
    assert "file=dir%2Cx/a.tour," in line
    assert line.endswith("a.tour: step 2: 50%25 off%0Asecond")


def test_cli_without_tours_or_directory_is_a_usage_error(tmp_path: Path) -> None:
    assert runner.invoke(app, ["verify", str(tmp_path)]).exit_code == 2
    assert runner.invoke(app, ["verify", str(tmp_path / "nope")]).exit_code == 2


def _prepend(repo: Path, file: str, count: int) -> None:
    target = repo / file
    comment = "".join(
        "// padding\n" if file.endswith((".go", ".ts", ".java")) else "# padding\n"
        for _ in range(count)
    )
    target.write_text(comment + target.read_text(encoding="utf-8"), encoding="utf-8")


def test_fix_moves_steps_after_lines_are_inserted(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "fastapi-service")
    tour_file = repo / ".tours" / "overview.tour"
    data = json.loads(tour_file.read_text(encoding="utf-8"))
    files = sorted({s["file"] for s in data["steps"] if str(s["file"]).endswith(".py")})
    for file in files:
        _prepend(repo, file, 7)
    _, before = verify_tour_file(tour_file, repo)
    assert before

    assert relocate_tour_file(tour_file, repo) > 0
    _, after = verify_tour_file(tour_file, repo)
    assert after == []
    moved = json.loads(tour_file.read_text(encoding="utf-8"))
    originals = {(s["file"], s["title"]): s["line"] for s in data["steps"]}
    for step in moved["steps"]:
        key = (step["file"], step["title"])
        if key in originals and step["file"] in files:
            # Steps whose range still holds the symbol are current and stay where they are.
            assert step["line"] in (originals[key], originals[key] + 7)


def test_fix_leaves_ambiguous_and_deleted_code_alone(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text(
        "\n\ndef run():\n    pass\n\ndef run():\n    pass\n", encoding="utf-8"
    )
    (repo / "b.py").write_text("x = 1\n", encoding="utf-8")
    tour = repo / "t.tour"
    tour.write_text(
        json.dumps(
            {
                "title": "t",
                "steps": [
                    {"file": "a.py", "line": 1, "title": "Core: run"},
                    {"file": "b.py", "line": 1, "title": "Core: gone"},
                ],
            }
        ),
        encoding="utf-8",
    )
    before = tour.read_text(encoding="utf-8")
    assert relocate_tour_file(tour, repo) == 0
    assert tour.read_text(encoding="utf-8") == before
    _, problems = verify_tour_file(tour, repo)
    assert len(problems) == 2


def test_cli_fix_reports_what_it_moved(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    data = json.loads((repo / ".tours" / "overview.tour").read_text(encoding="utf-8"))
    for file in {s["file"] for s in data["steps"] if str(s["file"]).endswith(".go")}:
        _prepend(repo, file, 4)
    assert runner.invoke(app, ["verify", str(repo)]).exit_code == 1
    fixed = runner.invoke(app, ["verify", str(repo), "--fix", "--json"])
    assert fixed.exit_code == 0, fixed.output
    payload = json.loads(fixed.output)
    assert payload["moved"] > 0
    assert payload["problems"] == []


def test_sarif_file_lists_stale_steps_on_the_tour_file(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    (repo / _first_step_file(repo)).unlink()
    out = tmp_path / "out.sarif"
    result = runner.invoke(app, ["verify", str(repo), "--sarif", str(out)])
    assert result.exit_code == 1
    log = json.loads(out.read_text(encoding="utf-8"))
    assert log["version"] == "2.1.0"
    results = log["runs"][0]["results"]
    assert results
    assert results[0]["ruleId"] == "stale-tour-step"
    assert "no longer exists" in results[0]["message"]["text"]
    location = results[0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert location == ".tours/overview.tour"


def test_sarif_file_is_written_empty_for_a_clean_tour(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    out = tmp_path / "clean.sarif"
    result = runner.invoke(app, ["verify", str(repo), "--sarif", str(out), "--json"])
    assert result.exit_code == 0
    assert json.loads(out.read_text(encoding="utf-8"))["runs"][0]["results"] == []
    assert json.loads(result.output)["problems"] == []


def test_unwritable_sarif_path_is_a_usage_error(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    result = runner.invoke(app, ["verify", str(repo), "--sarif", str(tmp_path / "no" / "x.sarif")])
    assert result.exit_code == 2
    assert "cannot write" in result.output


def _hand_written_tour(repo: Path, steps: list[dict[str, object]]) -> Path:
    tour = repo / ".tours" / "hand.tour"
    tour.parent.mkdir(exist_ok=True)
    tour.write_text(json.dumps({"title": "Hand written", "steps": steps}), encoding="utf-8")
    return tour


def test_directory_steps_must_exist_inside_the_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    tour = _hand_written_tour(
        repo,
        [
            {"directory": "src", "description": "ok"},
            {"directory": "gone", "description": "deleted"},
            {"directory": "../outside", "description": "escapes"},
            {"directory": "", "description": "invalid"},
        ],
    )
    steps, problems = verify_tour_file(tour, repo)
    assert steps == 4
    assert [p.step for p in problems] == [2, 3, 4]
    assert "no longer exists" in problems[0].message
    assert "outside the repository" in problems[1].message
    assert "invalid 'directory'" in problems[2].message


def test_pattern_steps_must_match_a_line(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("import os\n\ndef main():\n    pass\n", encoding="utf-8")
    tour = _hand_written_tour(
        repo,
        [
            {"file": "app.py", "pattern": r"def main\(", "description": "ok"},
            {"file": "app.py", "pattern": "def gone", "description": "stale"},
            {"file": "app.py", "pattern": "(unclosed", "description": "bad regex"},
            {"file": "app.py", "line": 3, "pattern": "def gone", "description": "line wins"},
        ],
    )
    _, problems = verify_tour_file(tour, repo)
    assert [p.step for p in problems] == [2, 3]
    assert "no longer matches" in problems[0].message
    assert "not a valid regex" in problems[1].message


def test_summary_appends_a_table_of_stale_steps(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    (repo / _first_step_file(repo)).unlink()
    out = tmp_path / "summary.md"
    out.write_text("# Existing\n", encoding="utf-8")
    result = runner.invoke(app, ["verify", str(repo), "--summary", str(out)])
    assert result.exit_code == 1
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Existing\n")
    assert "## Tour check" in text
    assert "| Tour file | Step | Problem |" in text
    assert "`.tours/overview.tour`" in text
    assert "no longer exists" in text


def test_summary_for_a_clean_tour_says_so(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    out = tmp_path / "summary.md"
    result = runner.invoke(app, ["verify", str(repo), "--summary", str(out)])
    assert result.exit_code == 0
    assert "All steps are current." in out.read_text(encoding="utf-8")


def test_summary_escapes_table_characters() -> None:
    problem = TourProblem(tour="t", step=2, message="a | b\nc")
    text = summary_markdown(VerifyResult(tours=1, steps=3, problems=(problem,)), Path("."))
    assert "| `t` | 2 | a \\| b c |" in text


def test_unwritable_summary_path_is_a_usage_error(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    result = runner.invoke(app, ["verify", str(repo), "--summary", str(tmp_path / "no" / "s.md")])
    assert result.exit_code == 2
    assert "cannot write" in result.output


def test_junit_has_one_test_case_per_tour_file(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    (repo / _first_step_file(repo)).unlink()
    out = tmp_path / "reports" / "verify.xml"
    out.parent.mkdir()
    result = runner.invoke(app, ["verify", str(repo), "--junit", str(out)])
    assert result.exit_code == 1
    root = ElementTree.fromstring(out.read_text(encoding="utf-8"))
    assert root.tag == "testsuite"
    assert root.attrib["tests"] == "1"
    assert root.attrib["failures"] == "1"
    case = root.find("testcase")
    assert case is not None
    assert case.attrib["name"] == ".tours/overview.tour"
    failure = case.find("failure")
    assert failure is not None
    assert failure.attrib["message"].endswith("problems") or failure.attrib["message"].endswith(
        "problem"
    )
    assert "no longer exists" in (failure.text or "")


def test_junit_for_a_clean_tour_passes(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    out = tmp_path / "verify.xml"
    result = runner.invoke(app, ["verify", str(repo), "--junit", str(out)])
    assert result.exit_code == 0
    root = ElementTree.fromstring(out.read_text(encoding="utf-8"))
    assert root.attrib["failures"] == "0"
    case = root.find("testcase")
    assert case is not None
    assert case.find("failure") is None


def test_junit_escapes_markup_and_drops_illegal_characters(tmp_path: Path) -> None:
    tour = tmp_path / 'a"<b>&.tour'
    problem = TourProblem(tour.name, 2, 'bad <tag> & \x01 "quote"\nnext', tour)
    xml = junit_report([tour], VerifyResult(1, 3, (problem,)), tmp_path)
    root = ElementTree.fromstring(xml)
    case = root.find("testcase")
    assert case is not None
    assert case.attrib["name"] == 'a"<b>&.tour'
    failure = case.find("failure")
    assert failure is not None
    assert failure.text == 'step 2: bad <tag> &  "quote"\nnext'


def test_unwritable_junit_path_is_a_usage_error(tmp_path: Path) -> None:
    repo = _repo_with_tour(tmp_path, "go-cli")
    result = runner.invoke(app, ["verify", str(repo), "--junit", str(tmp_path / "no" / "j.xml")])
    assert result.exit_code == 2
    assert "cannot write" in result.output
