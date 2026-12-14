"""Check ``.tour`` files against the working tree, so a committed tour that has rotted is caught."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from xml.sax.saxutils import quoteattr

_QUALIFIED_NAME = re.compile(r"[^\W\d]\w*(?:(?:\.|::|#)[^\W\d]\w*)*")


@dataclass(frozen=True)
class TourProblem:
    """One stale or malformed step in a ``.tour`` file."""

    tour: str
    step: int  # 1-based; 0 means the whole file
    message: str
    path: Path | None = None  # the .tour file, when known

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


def _escape_annotation(text: str, *, is_property: bool = False) -> str:
    escaped = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return escaped.replace(":", "%3A").replace(",", "%2C") if is_property else escaped


def github_annotation(problem: TourProblem, root: Path) -> str:
    """The problem as a GitHub Actions ``::error`` command, placed on its ``.tour`` file."""
    properties = ""
    if problem.path is not None:
        try:
            shown = problem.path.resolve().relative_to(root.resolve())
        except ValueError:
            shown = problem.path
        properties = (
            f" file={_escape_annotation(shown.as_posix(), is_property=True)},title=Stale tour"
        )
    return f"::error{properties}::{_escape_annotation(str(problem))}"


def _table_cell(text: str) -> str:
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def summary_markdown(result: VerifyResult, root: Path) -> str:
    """The verify result as Markdown for the GitHub job summary page."""
    heading = "## Tour check"
    counts = f"Checked {result.steps} steps in {result.tours} tours."
    if not result.problems:
        return f"{heading}\n\n{counts} All steps are current.\n"
    rows = [
        "| Tour file | Step | Problem |",
        "|---|---|---|",
    ]
    for problem in result.problems:
        shown = _relative_uri(problem.path, root) if problem.path is not None else problem.tour
        step = str(problem.step) if problem.step else "file"
        rows.append(f"| `{_table_cell(shown)}` | {step} | {_table_cell(problem.message)} |")
    noun = "problem" if len(result.problems) == 1 else "problems"
    return f"{heading}\n\n{counts} {len(result.problems)} {noun}:\n\n" + "\n".join(rows) + "\n"


def _relative_uri(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def sarif_report(
    problems: tuple[TourProblem, ...] | list[TourProblem], root: Path
) -> dict[str, Any]:
    """The problems as a SARIF 2.1.0 log, for GitHub code scanning (one result per problem)."""
    from codetour import __version__

    results: list[dict[str, Any]] = []
    for found in problems:
        result: dict[str, Any] = {
            "ruleId": "stale-tour-step",
            "level": "error",
            "message": {"text": str(found)},
        }
        if found.path is not None:
            result["locations"] = [
                {"physicalLocation": {"artifactLocation": {"uri": _relative_uri(found.path, root)}}}
            ]
        results.append(result)
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "codetour",
                        "version": __version__,
                        "rules": [
                            {
                                "id": "stale-tour-step",
                                "shortDescription": {
                                    "text": "Tour step no longer matches the code"
                                },
                            }
                        ],
                    }
                },
                "results": results,
            }
        ],
    }


# XML 1.0 cannot carry these at all, however they are escaped.
_XML_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _xml_attr(text: str) -> str:
    return quoteattr(_XML_ILLEGAL.sub("", text), {"\n": "&#10;", "\r": "&#13;", "\t": "&#9;"})


def _xml_text(text: str) -> str:
    cleaned = _XML_ILLEGAL.sub("", text)
    return cleaned.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def junit_report(tour_files: list[Path], result: VerifyResult, root: Path) -> str:
    """The result as JUnit XML: one test case per ``.tour`` file, failed when it has problems."""
    by_file: dict[Path, list[TourProblem]] = {}
    for found in result.problems:
        if found.path is not None:
            by_file.setdefault(found.path, []).append(found)
    failing = sum(1 for tour_file in tour_files if tour_file in by_file)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<testsuite name="codetour verify" tests="{len(tour_files)}" failures="{failing}"'
        ' errors="0" skipped="0">',
    ]
    for tour_file in tour_files:
        name = _relative_uri(tour_file, root)
        found_here = by_file.get(tour_file, [])
        if not found_here:
            lines.append(f'  <testcase classname="codetour.verify" name={_xml_attr(name)}/>')
            continue
        noun = "problem" if len(found_here) == 1 else "problems"
        body = "\n".join(
            f"{'step ' + str(p.step) if p.step else 'file'}: {p.message}" for p in found_here
        )
        lines.append(f'  <testcase classname="codetour.verify" name={_xml_attr(name)}>')
        lines.append(
            f'    <failure type="stale-tour-step" message="{len(found_here)} {noun}">'
            f"{_xml_text(body)}</failure>"
        )
        lines.append("  </testcase>")
    lines += ["</testsuite>", ""]
    return "\n".join(lines)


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


def _check_directory(name: str, number: int, directory: Any, root: Path) -> list[TourProblem]:
    if not isinstance(directory, str) or not directory:
        return [TourProblem(name, number, "has an invalid 'directory'")]
    target = (root / directory).resolve()
    if not target.is_relative_to(root.resolve()):
        return [TourProblem(name, number, f"{directory} points outside the repository")]
    if not target.is_dir():
        return [TourProblem(name, number, f"directory {directory} no longer exists")]
    return []


def _check_pattern(
    name: str, number: int, file: str, pattern: str, lines: list[str]
) -> list[TourProblem]:
    """A step anchored by a ``pattern`` (a regular expression CodeTour matches against lines)."""
    try:
        compiled = re.compile(pattern)
    except re.error as error:
        return [TourProblem(name, number, f"pattern {pattern!r} is not a valid regex: {error}")]
    if any(compiled.search(line) for line in lines):
        return []
    return [TourProblem(name, number, f"pattern {pattern!r} no longer matches any line of {file}")]


def _check_step(
    name: str, number: int, step: Any, root: Path, lines_cache: dict[Path, list[str] | None]
) -> list[TourProblem]:
    def problem(message: str) -> list[TourProblem]:
        return [TourProblem(name, number, message)]

    if not isinstance(step, dict):
        return problem("is not an object")
    file = step.get("file")
    directory = step.get("directory")
    if file is None and directory is not None:
        return _check_directory(name, number, directory, root)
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

    span = _step_span(step)
    if span is None:
        pattern = step.get("pattern")
        if isinstance(pattern, str) and pattern:
            return _check_pattern(name, number, file, pattern, lines)
        return []  # whole-file step
    start, end = span
    if not 1 <= start <= len(lines):
        return problem(f"{file} has {len(lines)} lines, but the step starts at line {start}")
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
        return 0, [TourProblem(name, 0, f"cannot be read as JSON: {error}", tour_file)]
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list):
        return 0, [TourProblem(name, 0, "has no 'steps' list", tour_file)]
    problems: list[TourProblem] = []
    cache: dict[Path, list[str] | None] = {}
    for number, step in enumerate(steps, start=1):
        problems.extend(
            replace(found, path=tour_file) for found in _check_step(name, number, step, root, cache)
        )
    return len(steps), problems


def verify_tours(tour_files: list[Path], root: Path) -> VerifyResult:
    steps = 0
    problems: list[TourProblem] = []
    for tour_file in tour_files:
        checked, found = verify_tour_file(tour_file, root)
        steps += checked
        problems.extend(found)
    return VerifyResult(len(tour_files), steps, tuple(problems))


_DEFINITION_KEYWORD = (
    r"(?:(?:export|public|private|protected|internal|static|async|abstract|final|override|pub|"
    r"default|open|data|sealed|suspend|partial)\s+)*"
    r"(?:def|class|function|func|fn|struct|interface|enum|trait|impl|type|module|object|fun|"
    r"record|protocol|extension|const|let|var|val)\b"
)


def _is_definition(line: str, symbol: str) -> bool:
    """Whether ``line`` declares ``symbol`` (rather than merely mentioning it)."""
    name = re.escape(symbol)
    if re.match(rf"\s*{_DEFINITION_KEYWORD}\s+{name}\b", line):
        return True
    if re.match(rf"\s*func\s*\([^)]*\)\s*{name}\b", line):  # Go method
        return True
    # Typed method declarations (Java, C#): ``public Order place(...) {``.
    return bool(re.match(rf"\s*(?:[\w<>\[\],.?*&]+\s+)+{name}\s*\([^;]*$", line))


def _step_span(step: dict[str, Any]) -> tuple[int, int] | None:
    """The 1-based inclusive line range a step shows, or None for a whole-file step."""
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
        return None
    return start, max(start, end or start)


def _shift(step: dict[str, Any], offset: int) -> None:
    if _int(step.get("line")) is not None:
        step["line"] += offset
    selection = step.get("selection")
    if isinstance(selection, dict):
        for edge in ("start", "end"):
            position = selection.get(edge)
            if isinstance(position, dict) and _int(position.get("line")) is not None:
                position["line"] += offset


def relocate_tour_file(tour_file: Path, root: Path) -> int:
    """Move steps whose symbol now sits elsewhere in the same file; return how many moved.

    A step is moved only when the symbol it was written for is defined on exactly one line of its
    file and the shifted range stays inside the file. Everything else is left for a human, and
    ``verify_tour_file`` keeps reporting it.
    """
    try:
        data = json.loads(tour_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list):
        return 0
    cache: dict[Path, list[str] | None] = {}
    moved = 0
    resolved_root = root.resolve()
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("file"), str) or not step["file"]:
            continue
        file = step["file"]
        target = (root / file).resolve()
        if not target.is_relative_to(resolved_root):
            continue
        title = step.get("title")
        symbol = _anchor_symbol(title, file) if isinstance(title, str) else None
        span = _step_span(step)
        if symbol is None or span is None:
            continue
        if target not in cache:
            try:
                cache[target] = target.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                cache[target] = None
        lines = cache[target]
        if lines is None:
            continue
        start, end = span
        if end <= len(lines) and symbol in "\n".join(lines[start - 1 : end]):
            continue  # still current
        found = [n for n, line in enumerate(lines, start=1) if _is_definition(line, symbol)]
        if len(found) != 1:
            continue
        offset = found[0] - start
        if found[0] + (end - start) > len(lines):
            continue
        _shift(step, offset)
        moved += 1
    if moved:
        tour_file.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return moved
