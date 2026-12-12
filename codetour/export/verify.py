"""Check ``.tour`` files against the working tree, so a committed tour that has rotted is caught."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_QUALIFIED_NAME = re.compile(r"[^\W\d]\w*(?:(?:\.|::|#)[^\W\d]\w*)*")


@dataclass(frozen=True)
class TourProblem:
    """One stale or malformed step in a ``.tour`` file."""

    tour: str
    step: int  # 1-based; 0 means the whole file
    message: str

    def __str__(self) -> str:
        where = f"step {self.step}" if self.step else "file"
        return f"{self.tour}: {where}: {self.message}"


@dataclass(frozen=True)
class VerifyResult:
    tours: int
    steps: int
    problems: tuple[TourProblem, ...]


def find_tour_files(path: Path) -> list[Path]:
    """The ``.tour`` files at ``path`` (a file, or a ``.tours`` directory searched one level)."""
    if path.is_file():
        return [path]
    return sorted(path.glob("*.tour")) if path.is_dir() else []


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _anchor_symbol(title: str, file: str) -> str | None:
    """The symbol a step was written for, when its title names one (``Chapter: Class.method``).

    Titles of file-level or route stops (``Program.cs``, ``GET /orders``) name no symbol.
    """
    _, separator, name = title.rpartition(": ")
    if not separator or not _QUALIFIED_NAME.fullmatch(name) or name == Path(file).name:
        return None
    return re.split(r"\.|::|#", name)[-1]


def _check_step(
    name: str, number: int, step: Any, root: Path, lines_cache: dict[Path, list[str] | None]
) -> list[TourProblem]:
    def problem(message: str) -> list[TourProblem]:
        return [TourProblem(name, number, message)]

    if not isinstance(step, dict):
        return problem("is not an object")
    file = step.get("file")
    if file is None:
        return []  # a content-only step has nothing to anchor
    if not isinstance(file, str) or not file:
        return problem("has an invalid 'file'")
    target = (root / file).resolve()
    if not target.is_relative_to(root.resolve()):
        return problem(f"{file} points outside the repository")
    if target not in lines_cache:
        try:
            lines_cache[target] = target.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            lines_cache[target] = None
    lines = lines_cache[target]
    if lines is None:
        return problem(f"{file} no longer exists")

    start = _int(step.get("line"))
    end = start
    selection = step.get("selection")
    if isinstance(selection, dict):
        sel_start = _int((selection.get("start") or {}).get("line"))
        sel_end = _int((selection.get("end") or {}).get("line"))
        if sel_start is not None and sel_end is not None:
            start = sel_start if start is None else start
            # An end of (last line + 1, column 1) selects through the final newline.
            end = sel_end - 1 if (selection["end"].get("character") or 1) == 1 else sel_end
    if start is None:
        return []  # directory or whole-file step
    if not 1 <= start <= len(lines):
        return problem(f"{file} has {len(lines)} lines, but the step starts at line {start}")
    end = max(start, end or start)
    if end > len(lines):
        return problem(f"{file} has {len(lines)} lines, but the step ends at line {end}")

    title = step.get("title")
    symbol = _anchor_symbol(title, file) if isinstance(title, str) else None
    if symbol and symbol not in "\n".join(lines[start - 1 : end]):
        return problem(f"'{symbol}' is no longer at {file}:{start}-{end} (the code has moved)")
    return []


def verify_tour_file(tour_file: Path, root: Path) -> tuple[int, list[TourProblem]]:
    """Return (steps checked, problems) for one ``.tour`` file."""
    name = tour_file.name
    try:
        data = json.loads(tour_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return 0, [TourProblem(name, 0, f"cannot be read as JSON: {error}")]
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list):
        return 0, [TourProblem(name, 0, "has no 'steps' list")]
    problems: list[TourProblem] = []
    cache: dict[Path, list[str] | None] = {}
    for number, step in enumerate(steps, start=1):
        problems.extend(_check_step(name, number, step, root, cache))
    return len(steps), problems


def verify_tours(tour_files: list[Path], root: Path) -> VerifyResult:
    steps = 0
    problems: list[TourProblem] = []
    for tour_file in tour_files:
        checked, found = verify_tour_file(tour_file, root)
        steps += checked
        problems.extend(found)
    return VerifyResult(len(tour_files), steps, tuple(problems))
