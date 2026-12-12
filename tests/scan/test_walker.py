from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

import pytest

from codetour.scan import Language, ScanLimits, SkipReason, scan_repo


def write(root: Path, rel: str, text: str = "x = 1\n") -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def paths(root: Path, **kwargs: Any) -> list[str]:
    return [f.path for f in scan_repo(root, ScanLimits(**kwargs)).files]


def test_returns_sorted_posix_paths_with_language_size_and_hash(tmp_path: Path) -> None:
    write(tmp_path, "pkg/b.py", "b = 2\n")
    write(tmp_path, "a.ts", "export const a = 1;\n")
    write(tmp_path, "README.md", "# hi")
    result = scan_repo(tmp_path)
    assert [f.path for f in result.files] == ["a.ts", "pkg/b.py"]
    first, second = result.files
    assert first.language is Language.TYPESCRIPT
    assert second.size == len(b"b = 2\n")
    assert second.sha256 == hashlib.sha256(b"b = 2\n").hexdigest()
    assert result.count_by_language() == {Language.PYTHON: 1, Language.TYPESCRIPT: 1}


def test_skips_vendored_build_and_hidden_directories(tmp_path: Path) -> None:
    for d in ("node_modules/x", "dist", "vendor/lib", ".git", ".venv", "__pycache__", "target"):
        write(tmp_path, f"{d}/skip.py")
    write(tmp_path, "src/keep.py")
    assert paths(tmp_path) == ["src/keep.py"]


def test_honours_root_and_nested_gitignore(tmp_path: Path) -> None:
    write(tmp_path, ".gitignore", "generated/\n*.gen.py\n")
    write(tmp_path, "generated/a.py")
    write(tmp_path, "keep.py")
    write(tmp_path, "x.gen.py")
    write(tmp_path, "sub/.gitignore", "local.py\n!x.gen.py\n")
    write(tmp_path, "sub/local.py")
    write(tmp_path, "sub/x.gen.py")
    write(tmp_path, "sub/other.py")
    write(tmp_path, "other/local.py")
    assert paths(tmp_path) == ["keep.py", "other/local.py", "sub/other.py", "sub/x.gen.py"]


def test_skips_oversized_binary_and_empty_files_and_reports_why(tmp_path: Path) -> None:
    write(tmp_path, "big.py", "x" * 200)
    (tmp_path / "bin.py").write_bytes(b"abc\0def")
    write(tmp_path, "empty.py", "  \n\n")
    write(tmp_path, "ok.py")
    result = scan_repo(tmp_path, ScanLimits(max_file_bytes=100))
    assert [f.path for f in result.files] == ["ok.py"]
    reasons = dict(result.skipped)
    assert reasons == {
        "big.py": SkipReason.OVERSIZED,
        "bin.py": SkipReason.BINARY,
        "empty.py": SkipReason.EMPTY,
    }


def test_max_files_truncates_deterministically(tmp_path: Path) -> None:
    for name in ("c.py", "a.py", "b.py", "d.py"):
        write(tmp_path, name)
    first = scan_repo(tmp_path, ScanLimits(max_files=2))
    second = scan_repo(tmp_path, ScanLimits(max_files=2))
    assert [f.path for f in first.files] == ["a.py", "b.py"] == [f.path for f in second.files]
    assert first.truncated is True
    assert scan_repo(tmp_path).truncated is False


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks unavailable")
def test_symlinks_are_not_followed_out_of_the_repo(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    outside = tmp_path / "outside"
    write(repo, "ok.py")
    write(outside, "secret.py")
    try:
        (repo / "linked_dir").symlink_to(outside, target_is_directory=True)
        (repo / "linked.py").symlink_to(outside / "secret.py")
        (repo / "broken.py").symlink_to(repo / "nowhere.py")
    except OSError:
        pytest.skip("cannot create symlinks here")
    result = scan_repo(repo)
    assert [f.path for f in result.files] == ["ok.py"]
    reasons = dict(result.skipped)
    assert reasons["linked.py"] is SkipReason.OUTSIDE_ROOT
    assert reasons["broken.py"] is SkipReason.UNREADABLE


def test_rejects_missing_root_and_bad_limits(tmp_path: Path) -> None:
    with pytest.raises(NotADirectoryError):
        scan_repo(tmp_path / "missing")
    with pytest.raises(ValueError, match="max_files"):
        ScanLimits(max_files=0)
    with pytest.raises(ValueError, match="max_file_bytes"):
        ScanLimits(max_file_bytes=0)


def test_codetourignore_and_exclude_patterns_skip_files(tmp_path: Path) -> None:
    write(tmp_path, ".codetourignore", "# not part of the tour\nscripts/\n*_pb2.py\n")
    for rel in (
        "app.py",
        "scripts/run.py",
        "api_pb2.py",
        "pkg/api_pb2.py",
        "pkg/core.py",
        "mig/001.py",
    ):
        write(tmp_path, rel)
    assert paths(tmp_path) == ["app.py", "mig/001.py", "pkg/core.py"]
    limits = ScanLimits(exclude=("mig/", "pkg/core.py"))
    assert [f.path for f in scan_repo(tmp_path, limits).files] == ["app.py"]


def test_exclude_can_reinclude_nothing_hidden_by_gitignore_but_negation_works(
    tmp_path: Path,
) -> None:
    write(tmp_path, ".codetourignore", "*.py\n!keep.py\n")
    write(tmp_path, "keep.py")
    write(tmp_path, "drop.py")
    assert paths(tmp_path) == ["keep.py"]


def test_excluded_files_do_not_count_toward_max_files(tmp_path: Path) -> None:
    write(tmp_path, "a.py")
    write(tmp_path, "b.py")
    write(tmp_path, "c.py")
    result = scan_repo(tmp_path, ScanLimits(max_files=2, exclude=("a.py",)))
    assert [f.path for f in result.files] == ["b.py", "c.py"]
    assert not result.truncated


def test_include_keeps_only_matching_files_and_composes_with_exclude(tmp_path: Path) -> None:
    for rel in ("app.py", "services/api/main.py", "services/api/gen/x.py", "services/web/ui.py"):
        write(tmp_path, rel)
    assert paths(tmp_path, include=("services/api/",)) == [
        "services/api/gen/x.py",
        "services/api/main.py",
    ]
    assert paths(tmp_path, include=("services/api/",), exclude=("gen/",)) == [
        "services/api/main.py"
    ]
    assert paths(tmp_path, include=("app.py", "services/web/")) == ["app.py", "services/web/ui.py"]


def test_include_matches_files_outside_it_never_count_toward_max_files(tmp_path: Path) -> None:
    for rel in ("a.py", "b.py", "keep/c.py", "keep/d.py"):
        write(tmp_path, rel)
    result = scan_repo(tmp_path, ScanLimits(max_files=2, include=("keep/",)))
    assert [f.path for f in result.files] == ["keep/c.py", "keep/d.py"]
    assert not result.truncated
