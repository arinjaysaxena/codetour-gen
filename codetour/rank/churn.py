"""Git churn: how much, and how recently, each file has been edited."""

from __future__ import annotations

import math
import subprocess
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

HALF_LIFE_DAYS = 180.0
_SECONDS_PER_DAY = 86400.0
_MARKER = "@@commit "


def parse_numstat(
    log: str, now: datetime, half_life_days: float = HALF_LIFE_DAYS
) -> dict[str, float]:
    """Turn ``git log --numstat --format='@@commit %ct'`` output into recency-weighted churn.

    Each commit contributes ``(added + deleted) * 0.5 ** (age / half_life)`` to every file it
    touched, so a line edited yesterday counts about twice what one edited half a life ago.
    Binary files (``-`` counts) and renames are handled; paths use forward slashes.
    """
    scores: dict[str, float] = defaultdict(float)
    weight = 0.0
    for raw in log.splitlines():
        line = raw.rstrip("\n")
        if line.startswith(_MARKER):
            try:
                stamp = float(line[len(_MARKER) :].strip())
            except ValueError:
                weight = 0.0
                continue
            age_days = max(0.0, (now.timestamp() - stamp) / _SECONDS_PER_DAY)
            weight = math.pow(0.5, age_days / half_life_days)
            continue
        parts = line.split("\t")
        if len(parts) != 3 or weight == 0.0:
            continue
        added, deleted, path = parts
        if not (added.isdigit() and deleted.isdigit()):
            continue
        scores[_final_path(path)] += (int(added) + int(deleted)) * weight
    return dict(scores)


def _final_path(path: str) -> str:
    """Resolve git's rename notations ``old => new`` and ``dir/{old => new}/file``."""
    if "=>" not in path:
        return path
    if "{" in path:
        head, rest = path.split("{", 1)
        inner, tail = rest.split("}", 1)
        new = inner.split("=>", 1)[1].strip()
        return (head + new + tail).replace("//", "/")
    return path.split("=>", 1)[1].strip()


def git_churn(
    root: str | Path, now: datetime | None = None, half_life_days: float = HALF_LIFE_DAYS
) -> dict[str, float]:
    """Churn for a git work tree, or ``{}`` when ``root`` is not one (or git is unavailable)."""
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "log",
                "--numstat",
                f"--format={_MARKER}%ct",
                "--no-merges",
                "--relative",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if result.returncode != 0:
        return {}
    return parse_numstat(result.stdout, now or datetime.now(UTC), half_life_days)
