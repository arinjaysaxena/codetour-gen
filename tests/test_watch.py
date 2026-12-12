from __future__ import annotations

import re
import shutil
import urllib.request
from collections.abc import Callable
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

import codetour.cli as cli
from codetour.watch import Changes, diff_snapshots, snapshot, watch

runner = CliRunner()
FIXTURES = Path(__file__).parent / "fixtures" / "repos"
TEMPLATE = (
    '<!doctype html><html><body><div id="root"></div>\n'
    '<script id="codetour-data" type="application/json">null</script>\n'
    "</body></html>"
)


def test_diff_snapshots_classifies_changes() -> None:
    old = {"a.py": (1, 10), "b.py": (1, 10), "c.py": (1, 10)}
    new = {"a.py": (1, 10), "b.py": (2, 12), "d.py": (3, 5)}
    changes = diff_snapshots(old, new)
    assert changes == Changes(added=("d.py",), modified=("b.py",), removed=("c.py",))
    assert changes.count == 3
    assert changes.summary() == "1 added, 1 modified, 1 removed"
    assert not diff_snapshots(old, old)


def test_snapshot_lists_sources_and_skips_the_output_directory(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    (tmp_path / "tour").mkdir()
    (tmp_path / "tour" / "viewer.js").write_text("var x = 1;\n", encoding="utf-8")
    assert set(snapshot(tmp_path)) == {"a.py", "tour/viewer.js"}
    assert set(snapshot(tmp_path, exclude=tmp_path / "tour")) == {"a.py"}
    assert set(snapshot(tmp_path, exclude=tmp_path.parent / "elsewhere")) == {
        "a.py",
        "tour/viewer.js",
    }


def test_snapshot_detects_edits_and_deletions(tmp_path: Path) -> None:
    source = tmp_path / "a.py"
    source.write_text("a = 1\n", encoding="utf-8")
    before = snapshot(tmp_path)
    source.write_text("a = 12345\n", encoding="utf-8")
    assert diff_snapshots(before, snapshot(tmp_path)).modified == ("a.py",)
    source.unlink()
    assert diff_snapshots(before, snapshot(tmp_path)).removed == ("a.py",)


def _scripted(states: list[dict[str, tuple[int, int]]]) -> Callable[[], dict[str, tuple[int, int]]]:
    remaining = list(states)

    def take() -> dict[str, tuple[int, int]]:
        return remaining.pop(0) if len(remaining) > 1 else remaining[0]

    return take


def test_watch_reports_a_burst_of_edits_once() -> None:
    a, b = {"x.py": (1, 1)}, {"x.py": (2, 1), "y.py": (1, 1)}
    c = {"x.py": (3, 1), "y.py": (1, 1)}
    # baseline, first poll sees a change, settle sees more change, then stable
    take = _scripted([a, b, c, c])
    seen: list[Changes] = []
    done = False

    def on_change(changes: Changes) -> None:
        nonlocal done
        seen.append(changes)
        done = True

    watch(
        take, on_change, interval=0.01, settle=0.01, should_stop=lambda: done, sleep=lambda _: None
    )
    assert seen == [Changes(added=("y.py",), modified=("x.py",))]


def test_watch_stays_quiet_without_changes() -> None:
    polls = 0

    def take() -> dict[str, tuple[int, int]]:
        return {"x.py": (1, 1)}

    def stop() -> bool:
        nonlocal polls
        polls += 1
        return polls > 20

    watch(
        take, lambda _c: pytest.fail("no change expected"), should_stop=stop, sleep=lambda _: None
    )


def test_watch_rejects_bad_intervals() -> None:
    with pytest.raises(ValueError, match="interval"):
        watch(dict, lambda _c: None, interval=0)


def test_watch_command_rebuilds_after_a_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(FIXTURES / "go-cli", repo)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(TEMPLATE, encoding="utf-8")
    out = tmp_path / "site"
    served: list[str] = []

    def fake_watch(
        take_snapshot: Callable[[], dict[str, tuple[int, int]]],
        on_change: Callable[[Changes], None],
        *,
        interval: float,
    ) -> None:
        assert interval == 0.25
        before = take_snapshot()
        assert before
        assert not any(p.startswith("site/") for p in before)
        url = (out / "index.html").read_text(encoding="utf-8")
        assert "codetour-data" in url
        (out / "index.html").unlink()  # prove the rebuild rewrites the site
        on_change(Changes(modified=("main.go",)))
        assert (out / "index.html").is_file()
        served.append("rebuilt")

    monkeypatch.setattr(cli, "watch_changes", fake_watch)
    result = runner.invoke(
        cli.app,
        [
            "watch",
            str(repo),
            "-o",
            str(out),
            "--viewer",
            str(dist),
            "--no-cache",
            "--no-serve",
            "--interval",
            "0.25",
        ],
    )
    assert result.exit_code == 0, result.output
    assert served == ["rebuilt"]
    assert "Watching" in result.output
    assert "Changed: 1 modified; rebuilding" in result.output


def test_watch_command_survives_a_failed_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(FIXTURES / "go-cli", repo)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(TEMPLATE, encoding="utf-8")

    def explode(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("disk on fire")

    def fake_watch(
        take_snapshot: Callable[[], dict[str, tuple[int, int]]],
        on_change: Callable[[Changes], None],
        *,
        interval: float,
    ) -> None:
        monkeypatch.setattr(cli, "_render_site", explode)
        on_change(Changes(modified=("main.go",)))

    monkeypatch.setattr(cli, "watch_changes", fake_watch)
    result = runner.invoke(
        cli.app,
        ["watch", str(repo), "-o", str(tmp_path / "s"), "--viewer", str(dist), "--no-serve"],
    )
    assert result.exit_code == 0
    assert "rebuild failed: disk on fire" in result.output


def test_watch_command_stops_on_a_missing_viewer(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(FIXTURES / "go-cli", repo)
    result = runner.invoke(
        cli.app,
        ["watch", str(repo), "-o", str(tmp_path / "s"), "--viewer", str(tmp_path), "--no-serve"],
    )
    assert result.exit_code == 2
    assert "No built viewer" in result.output


def test_watch_command_serves_the_site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    shutil.copytree(FIXTURES / "go-cli", repo)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(TEMPLATE, encoding="utf-8")
    bodies: list[str] = []
    captured: list[str] = []

    def fake_watch(
        take_snapshot: Callable[[], dict[str, tuple[int, int]]],
        on_change: Callable[[Changes], None],
        *,
        interval: float,
    ) -> None:
        match = re.search(r"http://127\.0\.0\.1:(\d+)/", "".join(captured))
        assert match
        port = int(match.group(1))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as response:
            bodies.append(response.read().decode("utf-8"))

    real_echo = typer.echo

    def spy(message: object = None, *args: object, **kwargs: object) -> None:
        captured.append(str(message))
        real_echo(message, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(typer, "echo", spy)
    monkeypatch.setattr(cli, "watch_changes", fake_watch)
    result = runner.invoke(
        cli.app,
        ["watch", str(repo), "-o", str(tmp_path / "s"), "--viewer", str(dist), "--port", "0"],
    )
    assert result.exit_code == 0, result.output
    assert "codetour-data" in bodies[0]


def test_snapshot_honours_ignore_patterns(tmp_path: Path) -> None:
    for rel in ("a.py", "gen/b.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n", encoding="utf-8")
    assert set(snapshot(tmp_path)) == {"a.py", "gen/b.py"}
    assert set(snapshot(tmp_path, ignore=("gen/",))) == {"a.py"}


def test_snapshot_honours_include_patterns(tmp_path: Path) -> None:
    for rel in ("a.py", "svc/b.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n", encoding="utf-8")
    assert set(snapshot(tmp_path, include=("svc/",))) == {"svc/b.py"}
