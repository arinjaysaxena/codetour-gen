from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from codetour import __version__
from codetour.cli import app

runner = CliRunner()


def test_version_flag() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert f"codetour {__version__}" in result.output


def test_scan_prints_a_language_summary(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    (tmp_path / "b.go").write_text("package main\n", encoding="utf-8")
    result = runner.invoke(app, ["scan", str(tmp_path)])
    assert result.exit_code == 0
    assert "2 files (1 go, 1 python)" in result.output


def test_scan_json_output_is_machine_readable(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    result = runner.invoke(app, ["scan", str(tmp_path), "--json"])
    payload = json.loads(result.output)
    assert payload["files"] == ["a.py"]
    assert payload["languages"] == {"python": 1}
    assert payload["truncated"] is False


def test_scan_rejects_a_missing_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path / "nope")])
    assert result.exit_code == 2


def test_stats_reports_symbols_and_references_and_uses_the_cache(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text(
        "def f():\n    return g()\n\ndef g():\n    pass\n", encoding="utf-8"
    )
    first = runner.invoke(app, ["stats", str(tmp_path), "--workers", "1"])
    assert first.exit_code == 0
    assert "Parsed 1 files (python)" in first.output
    assert "2 symbols · 1 references" in first.output
    assert (tmp_path / ".codetour" / "cache").is_dir()

    second = runner.invoke(app, ["stats", str(tmp_path), "--no-cache"])
    assert second.exit_code == 0
    assert "2 symbols · 1 references" in second.output


def test_stats_rejects_a_missing_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["stats", str(tmp_path / "nope")])
    assert result.exit_code == 2


FIXTURE_REPOS = Path(__file__).parent / "fixtures" / "repos"


def test_json_prints_a_valid_narrated_tour() -> None:
    result = runner.invoke(app, ["json", str(FIXTURE_REPOS / "go-cli"), "--no-cache"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["schema_version"] == 1
    assert data["repo"] == "go-cli"
    assert data["chapters"][0]["kind"] == "entry"
    assert all(s["narration"]["source"] == "template" for c in data["chapters"] for s in c["stops"])


def test_json_writes_a_file_and_respects_depth(tmp_path: Path) -> None:
    quick = tmp_path / "quick.json"
    deep = tmp_path / "deep.json"
    repo = str(FIXTURE_REPOS / "spring-boot-app")
    for depth, target in (("quick", quick), ("deep", deep)):
        result = runner.invoke(
            app, ["json", repo, "-o", str(target), "--depth", depth, "--no-cache"]
        )
        assert result.exit_code == 0, result.output
        assert f"→ {target}" in result.output
    assert json.loads(quick.read_text(encoding="utf-8"))["depth"] == "quick"
    assert (
        json.loads(quick.read_text(encoding="utf-8"))["stats"]["stops"]
        <= json.loads(deep.read_text(encoding="utf-8"))["stats"]["stops"]
    )


def test_json_falls_back_to_templates_when_the_model_is_unreachable() -> None:
    result = runner.invoke(
        app,
        [
            "json",
            str(FIXTURE_REPOS / "go-cli"),
            "--no-cache",
            "--model",
            "m",
            "--base-url",
            "http://127.0.0.1:1/v1",
        ],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert all(s["narration"]["source"] == "template" for c in data["chapters"] for s in c["stops"])
    assert "model unreachable" in result.output


def test_json_rejects_a_missing_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["json", str(tmp_path / "nope")])
    assert result.exit_code == 2
    assert "is not a directory" in result.output


def test_scan_exclude_option_and_codetourignore(tmp_path: Path) -> None:
    for rel in ("a.py", "gen/b.py", "docs/c.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".codetourignore").write_text("docs/\n", encoding="utf-8")
    result = runner.invoke(app, ["scan", str(tmp_path), "--exclude", "gen/", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["files"] == ["a.py"]


def test_scan_include_option_restricts_to_a_subtree(tmp_path: Path) -> None:
    for rel in ("a.py", "svc/b.py", "svc/gen/c.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n", encoding="utf-8")
    args = ["scan", str(tmp_path), "--include", "svc/", "--exclude", "gen/", "--json"]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["files"] == ["svc/b.py"]
