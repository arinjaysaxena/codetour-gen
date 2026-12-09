"""A tour of what a change touches: the changed symbols and the code that depends on them."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from codetour.graph.build import CLASS_LIKE
from codetour.graph.symbols import SymbolEntry
from codetour.parse.models import SymbolKind
from codetour.plan.models import (
    SCHEMA_VERSION,
    Chapter,
    ChapterKind,
    LineSpan,
    Narration,
    Stop,
    Tour,
    TourStats,
)
from codetour.plan.planner import Planner
from codetour.plan.question import caller_first
from codetour.plan.trim import trim_definition

_TRIVIAL_NAMES = frozenset({"__init__", "constructor", "init", "new", "main"})
_CHANGED = {"quick": 6, "standard": 10, "deep": 16}
_RIPPLE = {"quick": 3, "standard": 5, "deep": 8}


class NoChangesError(ValueError):
    """The diff touches no code the engine understands."""


@dataclass(frozen=True)
class DiffSummary:
    changed_files: int
    changed_symbols: int
    skipped_files: tuple[str, ...]  # changed, but not source code the engine parses


def _touched(spans: Sequence[LineSpan], start: int, end: int) -> list[int]:
    lines: set[int] = set()
    for span in spans:
        lo, hi = max(span.start, start), min(span.end, end)
        lines.update(range(lo, hi + 1))
    return sorted(lines)


def _innermost(candidates: list[SymbolEntry]) -> list[SymbolEntry]:
    """Drop a class when one of its own methods is the thing that changed."""
    names = {(c.path, c.symbol.qualified_name) for c in candidates}
    keep: list[SymbolEntry] = []
    for entry in candidates:
        prefix = entry.symbol.qualified_name + "."
        if any(path == entry.path and name.startswith(prefix) for path, name in names):
            continue
        keep.append(entry)
    return keep


def plan_diff_tour(
    planner: Planner,
    changes: Mapping[str, Sequence[LineSpan]],
    *,
    repo: str,
    base: str,
) -> tuple[Tour, DiffSummary]:
    """Plan a tour of the changed code (callers first) plus what calls into it."""
    code, ranking = planner.code, planner.ranking
    wanted = (SymbolKind.FUNCTION, SymbolKind.METHOD, *CLASS_LIKE)
    known = set(code.table.files())
    skipped = tuple(sorted(p for p in changes if p not in known))

    candidates: dict[str, list[int]] = {}
    in_scope = [p for p in sorted(changes) if p in known and p not in ranking.excluded]
    for path in in_scope:
        found = [
            SymbolEntry(path, s)
            for s in code.table.in_file(path)
            if s.kind in wanted
            and s.name not in _TRIVIAL_NAMES
            and _touched(changes[path], s.start_line, s.end_line)
        ]
        for entry in _innermost(found):
            candidates[entry.id] = _touched(
                changes[path], entry.symbol.start_line, entry.symbol.end_line
            )
    if not candidates:
        raise NoChangesError(
            f"no function or class changed relative to {base}"
            + (
                f" ({len(skipped)} changed file(s) are not source code the engine parses)"
                if skipped
                else ""
            )
        )

    changed = sorted(candidates, key=lambda s: (-planner.score(s), -len(candidates[s]), s))
    changed = changed[: _CHANGED[planner.depth.value]]
    chosen = set(changed)
    ripple_pool: dict[str, str] = {}
    for sid in changed:
        for caller in sorted(planner.index.incoming.get(sid, ())):
            site = code.table.get(caller)
            if (
                site is not None
                and caller not in chosen
                and site.path not in ranking.excluded
                and site.symbol.name not in _TRIVIAL_NAMES
                and site.symbol.kind in wanted
            ):
                ripple_pool.setdefault(caller, sid)
    ripple = sorted(ripple_pool, key=lambda s: (-planner.score(s), s))[
        : _RIPPLE[planner.depth.value]
    ]

    relevance = {sid: 1.0 + planner.score(sid) for sid in [*changed, *ripple]}
    ordered_changed = caller_first(changed, planner, relevance)
    ordered_ripple = caller_first(ripple, planner, relevance)

    number = 0
    previous: str | None = None
    changed_stops: list[Stop] = []
    for sid in ordered_changed:
        target = code.table.get(sid)
        if target is None:
            continue
        number += 1
        lines = candidates[sid]
        stop = planner.stop(number, target, f"changed · {len(lines)} line(s)", previous)
        sym = target.symbol
        shown = trim_definition(
            planner.lines(target.path),
            sym.start_line,
            sym.end_line,
            len(sym.signature.splitlines()) or 1,
            lines,
            planner.budget.cap,
        )
        changed_stops.append(stop.model_copy(update={"shown": shown}))
        previous = sid
    ripple_stops: list[Stop] = []
    for sid in ordered_ripple:
        target = code.table.get(sid)
        if target is None:
            continue
        number += 1
        via = code.table.get(ripple_pool[sid])
        via_name = via.symbol.qualified_name if via else "changed code"
        ripple_stops.append(planner.stop(number, target, f"impacted · calls {via_name}", None))
    chapters = [
        Chapter(
            kind=ChapterKind.FLOW,
            title=f"What changed since {base}",
            summary=Narration(
                summary=f"{len(changed_stops)} changed function(s) or class(es), callers first: "
                + " → ".join(f"`{s.name}`" for s in changed_stops)
                + ".",
                source="template",
            ),
            stops=tuple(changed_stops),
        )
    ]
    if ripple_stops:
        chapters.append(
            Chapter(
                kind=ChapterKind.DOMAIN,
                title="What depends on it",
                summary=Narration(
                    summary="Unchanged code that calls the changed code and may behave "
                    "differently now: " + ", ".join(f"`{s.name}`" for s in ripple_stops) + ".",
                    source="template",
                ),
                stops=tuple(ripple_stops),
            )
        )
    tour = Tour(
        schema_version=SCHEMA_VERSION,
        repo=repo,
        depth=planner.depth,
        stats=TourStats(
            files=len(code.table.files()),
            symbols=len(code.table),
            entry_points=len(planner.entries),
            stops=number,
        ),
        chapters=tuple(chapters),
    )
    return tour, DiffSummary(len(in_scope), len(candidates), skipped)
