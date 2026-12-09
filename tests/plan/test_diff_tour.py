from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.gitdiff import GitError
from codetour.pipeline import analyse, build_diff_tour, tell_tour
from codetour.plan import ChapterKind, NoChangesError
from tests.plan.test_planner import SHOP, write

runner = CliRunner()


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    write(tmp_path, SHOP)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "base")
    return tmp_path


def change_pricing(root: Path) -> None:
    pricing = root / "app" / "pricing.py"
    pricing.write_text(
        pricing.read_text(encoding="utf-8").replace(
            "return sum(items)", "return round(sum(items) * 1.2, 2)"
        ),
        encoding="utf-8",
    )


def test_the_changed_function_and_its_callers_make_the_tour(shop: Path) -> None:
    change_pricing(shop)
    tour, summary = build_diff_tour(analyse(shop, use_git=False, workers=1), "HEAD")
    changed = tour.chapters[0]
    assert changed.kind is ChapterKind.FLOW
    assert [s.name for s in changed.stops] == ["total_for"]
    assert changed.stops[0].role == "changed · 1 line(s)"
    impacted = tour.chapters[1]
    assert "depends" in impacted.title
    assert [s.name for s in impacted.stops] == ["Checkout.place"]
    assert impacted.stops[0].role == "impacted · calls total_for"
    assert (summary.changed_files, summary.changed_symbols) == (1, 1)


def test_the_changed_lines_are_the_ones_shown(shop: Path) -> None:
    lines = "\n".join(f"    x{i} = {i}" for i in range(40))
    (shop / "app" / "big.py").write_text(f"def big():\n{lines}\n    return 0\n", encoding="utf-8")
    git(shop, "add", ".")
    git(shop, "commit", "-q", "-m", "big")
    text = (
        (shop / "app" / "big.py").read_text(encoding="utf-8").replace("x30 = 30", "x30 = 'changed'")
    )
    (shop / "app" / "big.py").write_text(text, encoding="utf-8")
    tour, _ = build_diff_tour(analyse(shop, use_git=False, workers=1), "HEAD")
    stop = tour.chapters[0].stops[0]
    assert stop.name == "big"
    assert any(span.start <= 32 <= span.end for span in stop.shown)  # line 32 holds x30
    assert sum(span.length for span in stop.shown) <= 22


def test_a_changed_method_is_told_instead_of_its_class(shop: Path) -> None:
    checkout = shop / "app" / "checkout.py"
    checkout.write_text(
        checkout.read_text(encoding="utf-8").replace(
            "order = Order(customer, total)", "order = Order(customer.lower(), total)"
        ),
        encoding="utf-8",
    )
    tour, _ = build_diff_tour(analyse(shop, use_git=False, workers=1), "HEAD")
    assert [s.name for s in tour.chapters[0].stops] == ["Checkout.place"]


def test_tests_and_non_code_are_left_out_and_reported(shop: Path) -> None:
    (shop / "README.md").write_text("# changed\n", encoding="utf-8")
    test_file = shop / "tests" / "test_checkout.py"
    test_file.write_text(
        test_file.read_text(encoding="utf-8") + "\n\ndef test_more():\n    pass\n", encoding="utf-8"
    )
    with pytest.raises(NoChangesError, match="no function or class changed relative to HEAD"):
        build_diff_tour(analyse(shop, use_git=False, workers=1), "HEAD")


def test_an_unknown_base_is_a_git_error(shop: Path) -> None:
    with pytest.raises(GitError):
        build_diff_tour(analyse(shop, use_git=False, workers=1), "nope")


def test_narration_describes_the_change(shop: Path) -> None:
    change_pricing(shop)
    tour, report = tell_tour(analyse(shop, use_git=False, workers=1), base="HEAD")
    assert not report.problems
    first, second = tour.stops
    assert first.narration is not None
    assert "was changed in this diff" in first.narration.summary
    assert second.narration is not None
    assert "was not changed, but it calls `total_for`" in second.narration.summary
    assert tour.chapters[0].summary is not None
    assert "What changed" not in tour.chapters[0].summary.summary


class TestCli:
    def test_json_tour_since_a_base(self, shop: Path) -> None:
        change_pricing(shop)
        result = runner.invoke(app, ["json", str(shop), "--base", "HEAD", "--no-cache"])
        assert result.exit_code == 0, result.output
        assert "changed · 1 line(s)" in result.output
        assert "impacted · calls total_for" in result.output

    def test_nothing_changed_exits_1(self, shop: Path) -> None:
        result = runner.invoke(app, ["json", str(shop), "--base", "HEAD", "--no-cache"])
        assert result.exit_code == 1
        assert "no function or class changed relative to HEAD" in result.output

    def test_bad_revision_exits_2(self, shop: Path) -> None:
        result = runner.invoke(app, ["json", str(shop), "--base", "nope", "--no-cache"])
        assert result.exit_code == 2
        assert "Traceback" not in result.output

    def test_question_and_base_conflict(self, shop: Path) -> None:
        result = runner.invoke(
            app, ["json", str(shop), "--base", "HEAD", "-q", "checkout", "--no-cache"]
        )
        assert result.exit_code == 2
        assert "either --question or --base" in result.output
