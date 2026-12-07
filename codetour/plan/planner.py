"""Turn the dependency graph, the ranking and the entry points into a chaptered tour.

Chapters: *Entry* (where execution or requests enter), *Flow* (the heaviest call path from an
entry point towards the domain), *Core domain* (the highest-ranked models and services not yet
visited) and *Infrastructure* (persistence, clients and configuration). Everything is derived from
the analysis; ties break on ids so the same repository always gives the same tour.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache

from codetour.entry.models import EntryKind, EntryPoint
from codetour.graph.build import CLASS_LIKE, CodeGraph, EdgeKind
from codetour.graph.models import Confidence
from codetour.graph.symbols import SymbolEntry
from codetour.parse.models import SymbolKind
from codetour.plan.models import (
    SCHEMA_VERSION,
    Chapter,
    ChapterKind,
    Depth,
    EntryRef,
    LineSpan,
    Link,
    Neighbor,
    Stop,
    Tour,
    TourStats,
)
from codetour.plan.trim import trim_definition
from codetour.rank.score import Ranking

_LINK_KINDS = frozenset(
    {EdgeKind.CALL, EdgeKind.INSTANTIATE, EdgeKind.EXTENDS, EdgeKind.IMPLEMENTS}
)
_FLOW_KINDS = frozenset({EdgeKind.CALL, EdgeKind.INSTANTIATE})
_ENTRY_PRIORITY = {
    EntryKind.PROGRAM: 0,
    EntryKind.UI: 1,
    EntryKind.HTTP: 2,
    EntryKind.CLI: 3,
    EntryKind.JOB: 4,
}
_INFRA_TOKENS = frozenset(
    {
        *("db", "database", "repo", "repos", "repository", "repositories", "store", "stores"),
        *("storage", "persistence", "dao", "orm", "migration", "migrations", "sql", "redis"),
        *("client", "clients", "config", "configuration", "settings", "cache", "queue"),
        *("broker", "adapter", "adapters", "gateway", "logging", "logger", "kafka", "s3"),
        *("infra", "infrastructure", "middleware"),
    }
)
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
_TRIVIAL_NAMES = frozenset({"__init__", "constructor", "init", "new", "main"})
NEIGHBOR_LIMIT = 4
_ENTRY_LOOKAHEAD = 3  # decorators and annotations sit just above the definition they decorate


@dataclass(frozen=True)
class Budget:
    entry: int
    flow: int
    domain: int
    infrastructure: int
    cap: int  # shown lines per stop

    @property
    def total(self) -> int:
        return self.entry + self.flow + self.domain + self.infrastructure


BUDGETS: dict[Depth, Budget] = {
    Depth.QUICK: Budget(2, 3, 3, 2, cap=14),
    Depth.STANDARD: Budget(3, 5, 5, 3, cap=22),
    Depth.DEEP: Budget(5, 8, 8, 4, cap=36),
}

_TITLES = {
    ChapterKind.ENTRY: "Entry: where execution starts",
    ChapterKind.FLOW: "Flow: what happens next",
    ChapterKind.DOMAIN: "Core domain: the model and its rules",
    ChapterKind.INFRASTRUCTURE: "Infrastructure: storage, clients and configuration",
}


def is_infrastructure(path: str, name: str) -> bool:
    """Whether a symbol is plumbing (persistence, clients, config) rather than domain logic."""
    words = {
        w.lower()
        for part in (*path.rsplit(".", 1)[0].split("/"), name)
        for w in _WORD.findall(part)
    }
    return bool(words & _INFRA_TOKENS)


@dataclass(frozen=True)
class _Out:
    dst: str
    kind: EdgeKind
    confidence: Confidence
    line: int


class _Index:
    """Edges into symbols (from symbols, or from a file's module-level code), indexed once."""

    def __init__(self, code: CodeGraph) -> None:
        self.out: dict[str, list[_Out]] = defaultdict(list)
        self.incoming: dict[str, set[str]] = defaultdict(set)
        for src, dst, kind, confidence, line in code.edges(min_confidence=Confidence.MEDIUM):
            if kind not in _LINK_KINDS or "::" not in dst or src == dst:
                continue
            self.out[src].append(_Out(dst, kind, confidence, line))
            self.incoming[dst].add(src)

    def link(self, src: str, dst: str) -> Link | None:
        found = [o for o in self.out.get(src, ()) if o.dst == dst]
        if not found:
            return None
        best = max(found, key=lambda o: (o.confidence is Confidence.HIGH, o.kind is EdgeKind.CALL))
        return Link(kind=best.kind, confidence=best.confidence)


def plan_tour(
    code: CodeGraph,
    ranking: Ranking,
    entries: Sequence[EntryPoint],
    read: Callable[[str], str],
    *,
    repo: str,
    depth: Depth = Depth.STANDARD,
) -> Tour:
    """Plan a tour of 10-25 stops (fewer for a tiny repository), grouped into chapters."""
    return _Planner(code, ranking, entries, read, depth).plan(repo)


class _Planner:
    def __init__(
        self,
        code: CodeGraph,
        ranking: Ranking,
        entries: Sequence[EntryPoint],
        read: Callable[[str], str],
        depth: Depth,
    ) -> None:
        self.code = code
        self.ranking = ranking
        self.depth = depth
        self.budget = BUDGETS[depth]
        self.entries = [e for e in entries if e.path not in ranking.excluded]
        self.index = _Index(code)
        self._score = {s.id: s.score for s in ranking.symbols}
        self._file_score = {f.path: f.score for f in ranking.files}
        self._read = cache(read)

    # -- helpers -----------------------------------------------------------------------------

    def score(self, symbol_id: str) -> float:
        return self._score.get(symbol_id, 0.0)

    def _lines(self, path: str) -> list[str]:
        return self._read(path).splitlines()

    def _entry_target(self, entry: EntryPoint) -> SymbolEntry | None:
        table = self.code.table
        if entry.symbol:
            sym = table.lookup(entry.path, entry.symbol)
            if sym:
                return SymbolEntry(entry.path, sym)
        syms = table.in_file(entry.path)
        ahead = [s for s in syms if 0 <= s.start_line - entry.line <= _ENTRY_LOOKAHEAD]
        if ahead:
            return SymbolEntry(entry.path, min(ahead, key=lambda s: (s.start_line, s.end_line)))
        around = [s for s in syms if s.start_line <= entry.line <= s.end_line]
        if around:
            return SymbolEntry(
                entry.path, min(around, key=lambda s: (s.end_line - s.start_line, s.start_line))
            )
        return None

    def _neighbors(self, ids: Sequence[str], exclude: str) -> tuple[tuple[Neighbor, ...], int]:
        """The best-ranked related symbols (capped) and how many there are in total."""
        found: list[SymbolEntry] = []
        for sid in sorted({i for i in ids if i != exclude}, key=lambda i: (-self.score(i), i)):
            entry = self.code.table.get(sid)
            if entry is not None and entry.path not in self.ranking.excluded:
                found.append(entry)
        shown = tuple(
            Neighbor(
                id=e.id,
                name=e.symbol.qualified_name,
                path=e.path,
                line=e.symbol.start_line,
                signature=e.symbol.signature,
            )
            for e in found[:NEIGHBOR_LIMIT]
        )
        return shown, len(found)

    def _stop(
        self,
        number: int,
        entry: SymbolEntry,
        role: str,
        previous: str | None,
        entry_ref: EntryRef | None = None,
    ) -> Stop:
        sym = entry.symbol
        key_lines = [o.line for o in sorted(self.index.out.get(entry.id, ()), key=lambda o: o.line)]
        shown = trim_definition(
            self._lines(entry.path),
            sym.start_line,
            sym.end_line,
            len(sym.signature.splitlines()) or 1,
            key_lines,
            self.budget.cap,
        )
        callees = [o.dst for o in self.index.out.get(entry.id, ()) if o.kind in _FLOW_KINDS]
        callers, n_callers = self._neighbors(
            sorted(self.index.incoming.get(entry.id, ())), entry.id
        )
        called, n_callees = self._neighbors(callees, entry.id)
        return Stop(
            number=number,
            symbol_id=entry.id,
            name=sym.qualified_name,
            kind=sym.kind.value,
            path=entry.path,
            start_line=sym.start_line,
            end_line=sym.end_line,
            shown=shown,
            signature=sym.signature,
            role=role,
            entry=entry_ref,
            link_from_previous=self.index.link(previous, entry.id) if previous else None,
            callers=callers,
            callees=called,
            n_callers=n_callers,
            n_callees=n_callees,
            score=round(self.score(entry.id), 4),
        )

    def _file_stop(self, number: int, entry: EntryPoint, role: str) -> Stop:
        lines = self._lines(entry.path)
        total = max(len(lines), 1)
        start = max(1, entry.line - 2)
        end = min(total, start + self.budget.cap - 1)
        return Stop(
            number=number,
            symbol_id=None,
            name=entry.path.rsplit("/", 1)[-1],
            kind="file",
            path=entry.path,
            start_line=start,
            end_line=end,
            shown=(LineSpan(start=start, end=end),),
            signature=lines[entry.line - 1].strip()
            if 0 < entry.line <= len(lines)
            else entry.label,
            role=role,
            entry=EntryRef(kind=entry.kind, framework=entry.framework, label=entry.label),
            score=round(self._file_score.get(entry.path, 0.0), 4),
        )

    # -- chapters ----------------------------------------------------------------------------

    def _ordered_entries(self) -> list[EntryPoint]:
        return sorted(
            self.entries,
            key=lambda e: (
                _ENTRY_PRIORITY[e.kind],
                -self._file_score.get(e.path, 0.0),
                e.path,
                e.line,
                e.label,
            ),
        )

    def _pick_entries(self) -> list[tuple[EntryPoint, SymbolEntry | None]]:
        """Top entry points, with at most half the budget spent on routes of one file."""
        per_file_limit = max(1, (self.budget.entry + 1) // 2)
        used: dict[str, int] = defaultdict(int)
        seen: set[str] = set()
        picked: list[tuple[EntryPoint, SymbolEntry | None]] = []
        for entry in self._ordered_entries():
            if len(picked) == self.budget.entry:
                break
            target = self._entry_target(entry)
            key = target.id if target else f"{entry.path}:{entry.line}"
            if key in seen or used[entry.path] >= per_file_limit:
                continue
            seen.add(key)
            used[entry.path] += 1
            picked.append((entry, target))
        return picked

    def _flow_path(self, starts: Sequence[str], visited: set[str]) -> tuple[str | None, list[str]]:
        for start in starts:
            path: list[str] = []
            cur = start
            taken = set(visited)
            while len(path) < self.budget.flow:
                options = [
                    o
                    for o in self.index.out.get(cur, ())
                    if o.kind in _FLOW_KINDS
                    and o.dst not in taken
                    and (e := self.code.table.get(o.dst)) is not None
                    and e.path not in self.ranking.excluded
                    and not is_infrastructure(e.path, e.symbol.name)
                ]
                if not options:
                    break
                weight: dict[str, int] = defaultdict(int)
                calls: set[str] = set()
                for o in options:
                    weight[o.dst] += 1
                    if o.kind is EdgeKind.CALL:
                        calls.add(o.dst)
                # Calls carry the story forward; an instantiation is a dead end for the path.
                best = max(weight, key=lambda d: (d in calls, weight[d], self.score(d), d))
                path.append(best)
                taken.add(best)
                cur = best
            if path:
                return start, path
        return None, []

    def _symbols_for(self, chapter: ChapterKind, visited: set[str]) -> list[SymbolEntry]:
        wanted_infra = chapter is ChapterKind.INFRASTRUCTURE
        out: list[SymbolEntry] = []
        # A class whose members are already stops would be told twice.
        told = {
            (path, parent)
            for sid in visited
            if (found := self.code.table.get(sid)) is not None
            and (parent := found.symbol.parent) is not None
            and (path := found.path)
        }
        for ranked in self.ranking.symbols:
            if ranked.id in visited:
                continue
            entry = self.code.table.get(ranked.id)
            if entry is None or is_infrastructure(entry.path, entry.symbol.name) != wanted_infra:
                continue
            sym = entry.symbol
            if sym.name in _TRIVIAL_NAMES:
                continue
            if (entry.path, sym.qualified_name) in told:
                continue
            if (
                sym.kind is SymbolKind.METHOD
                and sym.parent
                and self.code.table.lookup(entry.path, sym.parent)
            ):
                continue  # the class tells the story; its methods come up through the flow
            if sym.kind not in CLASS_LIKE and sym.kind not in (
                SymbolKind.FUNCTION,
                SymbolKind.METHOD,
            ):
                continue
            out.append(entry)
        return out

    def plan(self, repo: str) -> Tour:
        number = 0
        visited: set[str] = set()
        chapters: list[Chapter] = []

        def add(kind: ChapterKind, stops: list[Stop]) -> None:
            if stops:
                chapters.append(Chapter(kind=kind, title=_TITLES[kind], stops=tuple(stops)))

        entry_stops: list[Stop] = []
        flow_starts: list[str] = []
        for entry, target in self._pick_entries():
            number += 1
            label = f"{entry.kind.value} entry · {entry.label}"
            ref = EntryRef(kind=entry.kind, framework=entry.framework, label=entry.label)
            if target is not None:
                entry_stops.append(self._stop(number, target, label, None, ref))
                visited.add(target.id)
                flow_starts.append(target.id)
            else:
                entry_stops.append(self._file_stop(number, entry, label))
                flow_starts.append(
                    entry.path
                )  # module-level code: the flow starts at what it calls
        add(ChapterKind.ENTRY, entry_stops)

        flow_stops: list[Stop] = []
        previous, path = self._flow_path(flow_starts, visited)
        for step, sid in enumerate(path, start=1):
            number += 1
            found = self.code.table.get(sid)
            if found is None:
                continue
            flow_stops.append(
                self._stop(number, found, f"flow step {step} of {len(path)}", previous)
            )
            visited.add(sid)
            previous = sid
        add(ChapterKind.FLOW, flow_stops)

        for kind, size, role in (
            (ChapterKind.DOMAIN, self.budget.domain, "core domain"),
            (ChapterKind.INFRASTRUCTURE, self.budget.infrastructure, "infrastructure"),
        ):
            stops: list[Stop] = []
            for found in self._symbols_for(kind, visited)[:size]:
                number += 1
                stops.append(self._stop(number, found, f"{role} · rank {len(stops) + 1}", None))
                visited.add(found.id)
            add(kind, stops)

        return Tour(
            schema_version=SCHEMA_VERSION,
            repo=repo,
            depth=self.depth,
            stats=TourStats(
                files=len(self.code.table.files()),
                symbols=len(self.code.table),
                entry_points=len(self.entries),
                stops=number,
            ),
            chapters=tuple(chapters),
        )
