"""Changed line ranges from ``git diff``: which lines of which files differ from a base revision."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from codetour.plan.models import LineSpan

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_FILE = re.compile(r"^\+\+\+ b/(.+)$")


class GitError(RuntimeError):
    """git is missing, the directory is not a repository, or the revision does not exist."""


def _git(root: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as error:
        raise GitError("git is not installed or not on PATH") from error
    if done.returncode != 0:
        detail = done.stderr.strip().splitlines()
        raise GitError(detail[-1] if detail else f"git {args[0]} failed")
    return done.stdout


def parse_unified_zero(diff: str) -> dict[str, list[LineSpan]]:
    """New-side line ranges per file from ``git diff --unified=0``.

    A pure deletion has no new lines, so the line where it happened is reported instead: the code
    around a removal changed meaning even though none of its own lines did.
    """
    changed: dict[str, list[LineSpan]] = {}
    current: str | None = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            match = _FILE.match(line)
            current = match.group(1) if match else None  # "+++ /dev/null": the file was deleted
            continue
        if current is None:
            continue
        hunk = _HUNK.match(line)
        if hunk is None:
            continue
        start = int(hunk.group(1))
        count = 1 if hunk.group(2) is None else int(hunk.group(2))
        span = (
            LineSpan(start=start, end=start + count - 1)
            if count
            else LineSpan(start=max(start, 1), end=max(start, 1))
        )
        changed.setdefault(current, []).append(span)
    return changed


def changed_lines(root: Path, base: str) -> dict[str, list[LineSpan]]:
    """Lines in the working tree of ``root`` that differ from revision ``base``."""
    _git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    top = Path(_git(root, "rev-parse", "--show-toplevel").strip())
    diff = _git(
        root,
        "-c",
        "core.quotepath=off",
        "diff",
        "--unified=0",
        "--no-color",
        "--no-ext-diff",
        "--no-renames",
        base,
        "--",
        ".",
    )
    prefix = Path(root).resolve().relative_to(top.resolve()).as_posix()
    parsed = parse_unified_zero(diff)
    if prefix in ("", "."):
        return parsed
    return {
        path.removeprefix(prefix + "/"): spans
        for path, spans in parsed.items()
        if path.startswith(prefix + "/")
    }
