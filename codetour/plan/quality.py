"""Measure how well a tour covers a repository, from the ranking the tour was planned with.

The numbers answer "did the tour show the code a newcomer most needs to know?" rather than
"is the prose good?": they use only the ranking, the detected entry points and the tour itself,
so they are deterministic and need no model.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from pydantic import BaseModel, ConfigDict, Field

from codetour.entry.models import EntryPoint
from codetour.plan.models import Tour
from codetour.rank import Ranking

DEFAULT_TOP = 20
DEFAULT_TOLERANCE = 0.02
_MISSED_LISTED = 5
_XML_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


class TourQuality(BaseModel):
    model_config = ConfigDict(frozen=True)

    stops: int = Field(ge=0)
    chapters: int = Field(ge=0)
    top: int = Field(ge=0, description="how many of the top-ranked symbols were considered")
    symbols_toured: int = Field(ge=0, description="of those, how many are a stop of the tour")
    symbol_coverage: float = Field(ge=0, le=1, description="symbols_toured / top")
    importance_coverage: float = Field(
        ge=0, le=1, description="share of the top symbols' importance that the toured ones hold"
    )
    files_considered: int = Field(ge=0)
    files_toured: int = Field(ge=0, description="top-ranked files containing at least one stop")
    file_coverage: float = Field(ge=0, le=1)
    entry_points: int = Field(ge=0)
    entry_points_toured: int = Field(ge=0)
    entry_coverage: float | None = Field(description="None when no entry point was detected")
    chapter_balance: float = Field(
        ge=0, le=1, description="normalised entropy of stops over chapters; 1 is perfectly even"
    )
    largest_chapter_share: float = Field(ge=0, le=1)
    narrated_by_model: float = Field(ge=0, le=1, description="share of stops narrated by a model")
    missed: tuple[str, ...] = Field(
        description="highest-ranked symbols the tour skips, as 'name (path)'"
    )


def _ratio(part: float, whole: float) -> float:
    return round(part / whole, 4) if whole > 0 else 0.0


def _balance(sizes: Sequence[int]) -> float:
    counts = [n for n in sizes if n > 0]
    if len(counts) <= 1:
        return 1.0  # a single chapter cannot be unbalanced against another
    total = sum(counts)
    entropy = -sum((n / total) * math.log(n / total) for n in counts)
    return round(entropy / math.log(len(counts)), 4)


def measure_tour(
    tour: Tour,
    ranking: Ranking,
    entries: Sequence[EntryPoint] = (),
    *,
    top: int = DEFAULT_TOP,
) -> TourQuality:
    """Score ``tour`` against the ``ranking`` it came from.

    ``top`` is how many top-ranked symbols and files count as "what a newcomer must see".
    """
    if top < 1:
        raise ValueError("top must be at least 1")
    stops = tour.stops
    toured_ids = {s.symbol_id for s in stops if s.symbol_id}
    toured_paths = {s.path for s in stops}

    symbols = ranking.top_symbols(top)
    hit = [s for s in symbols if s.id in toured_ids]
    weight = sum(s.score for s in symbols)
    files = ranking.top_files(top)
    files_hit = [f for f in files if f.path in toured_paths]

    reachable = [e for e in entries if e.path not in ranking.excluded]
    entries_hit = [
        e
        for e in reachable
        if any(s.path == e.path and s.start_line <= e.line <= s.end_line for s in stops)
    ]

    sizes = [len(c.stops) for c in tour.chapters]
    model_narrated = sum(1 for s in stops if s.narration and s.narration.source == "model")
    return TourQuality(
        stops=len(stops),
        chapters=len(tour.chapters),
        top=len(symbols),
        symbols_toured=len(hit),
        symbol_coverage=_ratio(len(hit), len(symbols)),
        importance_coverage=_ratio(sum(s.score for s in hit), weight),
        files_considered=len(files),
        files_toured=len(files_hit),
        file_coverage=_ratio(len(files_hit), len(files)),
        entry_points=len(reachable),
        entry_points_toured=len(entries_hit),
        entry_coverage=_ratio(len(entries_hit), len(reachable)) if reachable else None,
        chapter_balance=_balance(sizes),
        largest_chapter_share=_ratio(max(sizes, default=0), len(stops)),
        narrated_by_model=_ratio(model_narrated, len(stops)),
        missed=tuple(f"{s.name} ({s.path})" for s in symbols if s.id not in toured_ids)[
            :_MISSED_LISTED
        ],
    )


def gate_failures(
    quality: TourQuality,
    min_coverage: float | None = None,
    min_entry_coverage: float | None = None,
    min_balance: float | None = None,
    baseline: TourQuality | None = None,
    tolerance: float = DEFAULT_TOLERANCE,
    *,
    min_file_coverage: float | None = None,
) -> list[tuple[str, str]]:
    """The quality gates that are set and not met, as ``(type, message)`` pairs.

    A repository with no detected entry point has nothing to tour, so ``min_entry_coverage``
    is not applied to it. With a ``baseline``, every coverage metric that fell by more than
    ``tolerance`` is one more failure.
    """
    q = quality
    failures: list[tuple[str, str]] = []
    if min_coverage is not None and q.importance_coverage < min_coverage:
        failures.append(
            (
                "low-coverage",
                f"importance coverage {q.importance_coverage:.2f} "
                f"is below --min-coverage {min_coverage:.2f}",
            )
        )
    if (
        min_entry_coverage is not None
        and q.entry_coverage is not None
        and q.entry_coverage < min_entry_coverage
    ):
        failures.append(
            (
                "low-entry-coverage",
                f"entry point coverage {q.entry_coverage:.2f} "
                f"is below --min-entry-coverage {min_entry_coverage:.2f}",
            )
        )
    if min_balance is not None and q.chapter_balance < min_balance:
        failures.append(
            (
                "unbalanced",
                f"chapter balance {q.chapter_balance:.2f} is below --min-balance {min_balance:.2f}",
            )
        )
    if min_file_coverage is not None and q.file_coverage < min_file_coverage:
        failures.append(
            (
                "low-file-coverage",
                f"file coverage {q.file_coverage:.2f} "
                f"is below --min-file-coverage {min_file_coverage:.2f}",
            )
        )
    if baseline is not None:
        failures.extend(_regressions(q, baseline, tolerance))
    return failures


def _regressions(
    quality: TourQuality, baseline: TourQuality, tolerance: float
) -> list[tuple[str, str]]:
    """The metrics that fell against ``baseline`` by more than ``tolerance``."""
    metrics: list[tuple[str, str, float | None, float | None]] = [
        (
            "importance coverage",
            "importance-regression",
            quality.importance_coverage,
            baseline.importance_coverage,
        ),
        ("symbol coverage", "symbol-regression", quality.symbol_coverage, baseline.symbol_coverage),
        ("file coverage", "file-regression", quality.file_coverage, baseline.file_coverage),
        (
            "entry point coverage",
            "entry-regression",
            quality.entry_coverage,
            baseline.entry_coverage,
        ),
        (
            "chapter balance",
            "balance-regression",
            quality.chapter_balance,
            baseline.chapter_balance,
        ),
    ]
    failures: list[tuple[str, str]] = []
    for label, kind, now, before in metrics:
        if now is None or before is None:
            continue  # no entry point on one side: nothing to compare
        if before - now > tolerance + 1e-9:
            failures.append(
                (kind, f"{label} fell from {before:.2f} to {now:.2f} against the baseline")
            )
    return failures


def quality_markdown(
    repo: str,
    depth: str,
    quality: TourQuality,
    min_coverage: float | None = None,
    min_entry_coverage: float | None = None,
    min_balance: float | None = None,
    baseline: TourQuality | None = None,
    tolerance: float = DEFAULT_TOLERANCE,
    *,
    min_file_coverage: float | None = None,
) -> str:
    """The quality report as Markdown for the GitHub job summary page."""

    def pct(value: float) -> str:
        return f"{round(value * 100)}%"

    def cell(text: str) -> str:
        return text.replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")

    q = quality
    entry = (
        "none detected"
        if q.entry_coverage is None
        else f"{q.entry_points_toured}/{q.entry_points} ({pct(q.entry_coverage)})"
    )
    lines = [
        "## Tour quality",
        "",
        f"`{cell(repo)}` at depth `{depth}`: {q.stops} stops in {q.chapters} chapters.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Top symbols toured | {q.symbols_toured}/{q.top} ({pct(q.symbol_coverage)}) |",
        f"| Importance coverage | {pct(q.importance_coverage)} |",
        f"| Top files touched | {q.files_toured}/{q.files_considered} ({pct(q.file_coverage)}) |",
        f"| Entry points toured | {entry} |",
        f"| Chapter balance | {q.chapter_balance:.2f} "
        f"(largest chapter {pct(q.largest_chapter_share)} of stops) |",
    ]
    if q.narrated_by_model > 0:
        lines.append(f"| Narrated by a model | {pct(q.narrated_by_model)} |")
    if min_coverage is not None:
        passed = q.importance_coverage >= min_coverage
        verdict = "passed" if passed else "failed"
        lines += [
            "",
            f"**Gate {verdict}:** importance coverage {pct(q.importance_coverage)} "
            f"against a minimum of {pct(min_coverage)}.",
        ]
    extra = [
        (name, message)
        for name, message in gate_failures(
            q,
            None,
            min_entry_coverage,
            min_balance,
            baseline,
            tolerance,
            min_file_coverage=min_file_coverage,
        )
    ]
    if (
        min_entry_coverage is not None
        or min_balance is not None
        or min_file_coverage is not None
        or baseline is not None
    ):
        if extra:
            lines += ["", "**Further gates failed:**", ""]
            lines += [f"- {cell(message)}" for _, message in extra]
        else:
            lines += ["", "**Further gates passed.**"]
    if q.missed:
        lines += ["", "Highest ranked, skipped:", ""]
        lines += [f"- `{cell(item)}`" for item in q.missed]
    return "\n".join(lines) + "\n"


def quality_annotation(kind: str, message: str) -> str:
    """One unmet gate as a GitHub Actions ``::error`` command titled with its gate type."""
    text = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    title = f"Tour quality: {kind}".replace("%", "%25").replace(":", "%3A").replace(",", "%2C")
    return f"::error title={title}::{text}"


def quality_junit(
    repo: str,
    depth: str,
    quality: TourQuality,
    min_coverage: float | None = None,
    min_entry_coverage: float | None = None,
    min_balance: float | None = None,
    baseline: TourQuality | None = None,
    tolerance: float = DEFAULT_TOLERANCE,
    *,
    min_file_coverage: float | None = None,
) -> str:
    """The quality result as JUnit XML for CI test views.

    One test case, ``importance coverage``, fails when any gate that is set is not met (one
    ``failure`` element per gate); the full report is attached as its output so the metrics show
    in the test view.
    """
    q = quality
    name = quoteattr(_XML_ILLEGAL.sub("", f"{repo} importance coverage ({depth})"))
    failures = gate_failures(
        q,
        min_coverage,
        min_entry_coverage,
        min_balance,
        baseline,
        tolerance,
        min_file_coverage=min_file_coverage,
    )
    failed = bool(failures)
    report = escape(_XML_ILLEGAL.sub("", "\n".join(format_quality(repo, depth, q))))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<testsuite name="codetour quality" tests="1" failures="{int(failed)}"'
        ' errors="0" skipped="0">',
        f'  <testcase classname="codetour.quality" name={name}>',
    ]
    for kind, message in failures:
        lines.append(f"    <failure type={quoteattr(kind)} message={quoteattr(message)}/>")
    lines += [
        f"    <system-out>{report}</system-out>",
        "  </testcase>",
        "</testsuite>",
        "",
    ]
    return "\n".join(lines)


def quality_sarif(
    repo: str,
    quality: TourQuality,
    min_coverage: float | None = None,
    min_entry_coverage: float | None = None,
    min_balance: float | None = None,
    baseline: TourQuality | None = None,
    tolerance: float = DEFAULT_TOLERANCE,
    *,
    min_file_coverage: float | None = None,
) -> dict[str, Any]:
    """The unmet quality gates as a SARIF 2.1.0 log, one error result per gate.

    The log is valid and empty when every gate that is set is met. Gate results have no source
    location: they describe the tour as a whole, and ``repo`` names it in the message.
    """
    from codetour import __version__

    descriptions = {
        "low-coverage": "Importance coverage is below --min-coverage",
        "low-entry-coverage": "Entry point coverage is below --min-entry-coverage",
        "unbalanced": "Chapter balance is below --min-balance",
        "low-file-coverage": "File coverage is below --min-file-coverage",
        "importance-regression": "Importance coverage fell against the baseline",
        "symbol-regression": "Symbol coverage fell against the baseline",
        "file-regression": "File coverage fell against the baseline",
        "entry-regression": "Entry point coverage fell against the baseline",
        "balance-regression": "Chapter balance fell against the baseline",
    }
    failures = gate_failures(
        quality,
        min_coverage,
        min_entry_coverage,
        min_balance,
        baseline,
        tolerance,
        min_file_coverage=min_file_coverage,
    )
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
                            {"id": kind, "shortDescription": {"text": text}}
                            for kind, text in descriptions.items()
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": kind,
                        "level": "error",
                        "message": {"text": f"{repo}: {message}"},
                    }
                    for kind, message in failures
                ],
            }
        ],
    }


def format_quality(repo: str, depth: str, quality: TourQuality) -> list[str]:
    """Human-readable report, one metric per line."""

    def pct(value: float) -> str:
        return f"{round(value * 100)}%"

    q = quality
    lines = [f"Tour quality for {repo} ({depth}: {q.stops} stops in {q.chapters} chapters)"]
    lines.append(
        f"  top symbols toured   {q.symbols_toured}/{q.top} ({pct(q.symbol_coverage)}), "
        f"{pct(q.importance_coverage)} by importance"
    )
    lines.append(
        f"  top files touched    {q.files_toured}/{q.files_considered} ({pct(q.file_coverage)})"
    )
    entry = (
        "none detected"
        if q.entry_coverage is None
        else f"{q.entry_points_toured}/{q.entry_points} ({pct(q.entry_coverage)})"
    )
    lines.append(f"  entry points toured  {entry}")
    lines.append(
        f"  chapter balance      {q.chapter_balance:.2f} "
        f"(largest chapter holds {pct(q.largest_chapter_share)} of the stops)"
    )
    if q.narrated_by_model > 0:
        lines.append(f"  narrated by a model  {pct(q.narrated_by_model)}")
    if q.missed:
        lines.append(f"  highest ranked, skipped: {', '.join(q.missed)}")
    return lines
