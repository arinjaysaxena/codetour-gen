from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from codetour.gitdiff import GitError, changed_lines, parse_unified_zero
from codetour.plan import LineSpan


def spans(*pairs: tuple[int, int]) -> list[LineSpan]:
    return [LineSpan(start=a, end=b) for a, b in pairs]


class TestParse:
    def test_added_and_modified_ranges_use_the_new_side(self) -> None:
        diff = (
            "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
            "@@ -3,2 +3,4 @@ def f():\n@@ -10 +12 @@\n"
        )
        assert parse_unified_zero(diff) == {"a.py": spans((3, 6), (12, 12))}

    def test_a_pure_deletion_marks_the_line_where_it_happened(self) -> None:
        diff = "--- a/a.py\n+++ b/a.py\n@@ -5,2 +4,0 @@\n@@ -1 +0,0 @@\n"
        assert parse_unified_zero(diff) == {"a.py": spans((4, 4), (1, 1))}

    def test_deleted_files_are_ignored(self) -> None:
        assert parse_unified_zero("--- a/a.py\n+++ /dev/null\n@@ -1,3 +0,0 @@\n") == {}

    def test_empty_diff(self) -> None:
        assert parse_unified_zero("") == {}


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    (tmp_path / "a.py").write_text("one\ntwo\nthree\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "base")
    return tmp_path


class TestChangedLines:
    def test_reports_committed_and_uncommitted_changes_since_the_base(self, repo: Path) -> None:
        (repo / "a.py").write_text("one\nTWO\nthree\nfour\n", encoding="utf-8")
        assert changed_lines(repo, "HEAD") == {"a.py": spans((2, 2), (4, 4))}

    def test_paths_are_relative_to_the_analysed_directory(self, repo: Path) -> None:
        sub = repo / "pkg"
        sub.mkdir()
        (sub / "b.py").write_text("x\n", encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "more")
        (sub / "b.py").write_text("y\n", encoding="utf-8")
        (repo / "a.py").write_text("changed\n", encoding="utf-8")
        assert changed_lines(sub, "HEAD") == {"b.py": spans((1, 1))}

    def test_unknown_revision(self, repo: Path) -> None:
        with pytest.raises(GitError):
            changed_lines(repo, "no-such-branch")

    def test_not_a_repository(self, tmp_path: Path) -> None:
        with pytest.raises(GitError):
            changed_lines(tmp_path, "HEAD")
