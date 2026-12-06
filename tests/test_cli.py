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
