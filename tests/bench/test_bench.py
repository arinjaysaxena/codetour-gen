from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from bench import run as bench


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def origin(tmp_path: Path) -> tuple[Path, str]:
    src = tmp_path / "origin"
    src.mkdir()
    _git(src, "init", "-q")
    (src / "app.py").write_text(
        "def helper() -> int:\n    return 1\n\n\ndef main() -> int:\n    return helper()\n"
    )
    _git(src, "add", ".")
    _git(src, "commit", "-q", "-m", "init")
    _git(src, "config", "uploadpack.allowAnySHA1InWant", "true")
    return src, _git(src, "rev-parse", "HEAD")


def test_checkout_pins_commit_and_is_reused(origin: tuple[Path, str], tmp_path: Path) -> None:
    src, commit = origin
    target = bench.Target("tiny", src.as_uri(), commit, "python")
    cache = tmp_path / "cache"
    first = bench.checkout(target, cache)
    assert _git(first, "rev-parse", "HEAD") == commit
    marker = first / "marker.txt"
    marker.write_text("kept")
    assert bench.checkout(target, cache) == first
    assert marker.exists()


def test_measure_reports_graph_size_and_stability(origin: tuple[Path, str], tmp_path: Path) -> None:
    src, commit = origin
    target = bench.Target("tiny", src.as_uri(), commit, "python")
    result = bench.measure(target, bench.checkout(target, tmp_path / "cache"))
    assert result.files == 1
    assert result.symbols >= 2
    assert result.stable
    assert "tiny" in bench.render([result])


def test_unknown_repository_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    assert bench.main(["nope"]) == 2
    assert "unknown repositories" in capsys.readouterr().err


def test_targets_are_pinned_to_full_commits() -> None:
    assert len({t.name for t in bench.TARGETS}) == len(bench.TARGETS)
    for target in bench.TARGETS:
        assert len(target.commit) == 40
        int(target.commit, 16)
