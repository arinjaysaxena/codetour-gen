"""Gitignore-aware repository walker with size limits.

The walk is deterministic: directories and files are visited in sorted order, so when the
file limit truncates a scan the same files are kept on every run and on every OS.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

import pathspec

from codetour.scan.languages import Language, detect_language

# Directories that never contain first-party source.
IGNORED_DIRS: frozenset[str] = frozenset(
    {
        "node_modules",
        "dist",
        "build",
        "out",
        "target",
        "obj",
        "coverage",
        "vendor",
        "venv",
        "__pycache__",
        "site-packages",
    }
)


IGNORE_FILE = ".codetourignore"


class SkipReason(StrEnum):
    OVERSIZED = "oversized"
    BINARY = "binary"
    EMPTY = "empty"
    UNREADABLE = "unreadable"
    OUTSIDE_ROOT = "outside-root"
    LIMIT = "limit"


@dataclass(frozen=True)
class ScanLimits:
    max_files: int = 5000
    max_file_bytes: int = 512 * 1024
    exclude: tuple[str, ...] = ()
    """Extra ``.gitignore``-style patterns, applied on top of ``.codetourignore``."""
    include: tuple[str, ...] = ()
    """When set, only files matching one of these ``.gitignore``-style patterns are kept."""

    def __post_init__(self) -> None:
        if self.max_files < 1:
            raise ValueError("max_files must be at least 1")
        if self.max_file_bytes < 1:
            raise ValueError("max_file_bytes must be at least 1")


@dataclass(frozen=True)
class SourceFile:
    """A supported source file. `path` is repo-relative with forward slashes on every OS."""

    path: str
    language: Language
    size: int
    sha256: str


@dataclass
class ScanResult:
    files: list[SourceFile] = field(default_factory=list)
    skipped: list[tuple[str, SkipReason]] = field(default_factory=list)

    @property
    def truncated(self) -> bool:
        return any(reason is SkipReason.LIMIT for _, reason in self.skipped)

    def count_by_language(self) -> dict[Language, int]:
        counts: dict[Language, int] = {}
        for f in self.files:
            counts[f.language] = counts.get(f.language, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: kv[0].value))

    def skipped_count(self, reason: SkipReason) -> int:
        return sum(1 for _, r in self.skipped if r is reason)


def _tool_rules(root: Path, patterns: tuple[str, ...]) -> pathspec.GitIgnoreSpec | None:
    """Patterns from the repository's ``.codetourignore`` followed by ``--exclude`` patterns."""
    try:
        lines = (root / IGNORE_FILE).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    lines.extend(patterns)
    return pathspec.GitIgnoreSpec.from_lines(lines) if lines else None


def _load_ignore(directory: Path) -> pathspec.GitIgnoreSpec | None:
    gitignore = directory / ".gitignore"
    try:
        lines = gitignore.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    return pathspec.GitIgnoreSpec.from_lines(lines)


def _is_ignored(rel: str, is_dir: bool, rules: list[tuple[str, pathspec.GitIgnoreSpec]]) -> bool:
    """Apply nested .gitignore files; a deeper file's last matching rule wins."""
    ignored = False
    for base, spec in rules:
        if base and not rel.startswith(base):
            continue
        sub = rel[len(base) :]
        candidate = sub + "/" if is_dir else sub
        result = spec.check_file(candidate)
        if result.include is not None:
            ignored = result.include
    return ignored


def _looks_binary(head: bytes) -> bool:
    return b"\0" in head


def scan_repo(root: str | Path, limits: ScanLimits | None = None) -> ScanResult:
    """Walk `root` and return supported, readable, non-empty source files sorted by path.

    Honours nested `.gitignore` files, skips vendored and build directories, hidden
    directories, oversized and binary files, and never follows symlinked directories.
    """
    limits = limits or ScanLimits()
    root_path = Path(root).resolve()
    if not root_path.is_dir():
        raise NotADirectoryError(f"{root} is not a directory")
    result = ScanResult()

    def visit(
        directory: Path, rel_dir: str, rules: list[tuple[str, pathspec.GitIgnoreSpec]]
    ) -> bool:
        """Return False once the file limit has stopped the walk."""
        local = _load_ignore(directory)
        if local is not None:
            rules = [*rules, (rel_dir, local)]
        try:
            names = sorted(os.listdir(directory))
        except OSError:
            result.skipped.append((rel_dir.rstrip("/") or ".", SkipReason.UNREADABLE))
            return True
        for name in names:
            full = directory / name
            rel = f"{rel_dir}{name}"
            if full.is_symlink() and full.is_dir():
                continue
            if full.is_dir():
                if name in IGNORED_DIRS or name.startswith("."):
                    continue
                if _is_ignored(rel, True, rules):
                    continue
                if not visit(full, rel + "/", rules):
                    return False
                continue
            language = detect_language(name)
            if language is None or _is_ignored(rel, False, rules):
                continue
            if keep is not None and not keep.match_file(rel):
                continue
            if not _add_file(full, rel, language):
                return False
        return True

    def _add_file(full: Path, rel: str, language: Language) -> bool:
        try:
            if full.is_symlink() and not full.resolve().is_relative_to(root_path):
                result.skipped.append((rel, SkipReason.OUTSIDE_ROOT))
                return True
            size = full.stat().st_size
            if size > limits.max_file_bytes:
                result.skipped.append((rel, SkipReason.OVERSIZED))
                return True
            data = full.read_bytes()
        except OSError:
            result.skipped.append((rel, SkipReason.UNREADABLE))
            return True
        if _looks_binary(data[:1024]):
            result.skipped.append((rel, SkipReason.BINARY))
            return True
        if not data.strip():
            result.skipped.append((rel, SkipReason.EMPTY))
            return True
        if len(result.files) >= limits.max_files:
            result.skipped.append((rel, SkipReason.LIMIT))
            return False
        result.files.append(SourceFile(rel, language, len(data), hashlib.sha256(data).hexdigest()))
        return True

    keep = pathspec.GitIgnoreSpec.from_lines(limits.include) if limits.include else None
    tool = _tool_rules(root_path, limits.exclude)
    visit(root_path, "", [("", tool)] if tool is not None else [])
    result.files.sort(key=lambda f: f.path)
    return result
