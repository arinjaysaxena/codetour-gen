"""A tour that answers a question ("how does checkout work?") by searching the code graph.

The question is reduced to content words. Symbols whose name, owner, path or signature contain
those words are the *matches*; their direct callers and callees are pulled in as *related* code,
because the answer to "how does X work" is usually the neighbourhood of X. The best candidates
become stops, ordered so that callers come before the code they call.
"""

from __future__ import annotations

import heapq
import re
from collections import defaultdict
from dataclasses import dataclass

from codetour.entry.models import EntryPoint
from codetour.graph.build import CLASS_LIKE
from codetour.graph.symbols import SymbolEntry
from codetour.parse.models import SymbolKind
from codetour.plan.models import (
    SCHEMA_VERSION,
    Chapter,
    ChapterKind,
    EntryRef,
    Narration,
    Stop,
    Tour,
    TourStats,
)
from codetour.plan.planner import Planner

_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
_STOPWORDS = frozenset(
    {
        *("a", "an", "the", "and", "or", "of", "in", "on", "to", "for", "from", "with", "by"),
        *("is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "these"),
        *("how", "what", "where", "when", "why", "who", "which", "does", "do", "did", "can"),
        *("work", "works", "working", "happen", "happens", "get", "gets", "use", "uses", "used"),
        *("code", "implemented", "implement", "implementation", "explain", "show", "me", "i"),
        *("about", "there", "my", "our", "your", "we", "you", "at", "as", "via", "into"),
    }
)
_TRIVIAL_NAMES = frozenset({"__init__", "constructor", "init", "new", "main"})
_SEEDS = 6
_PROPAGATION = 0.35
_NAME, _OWNER, _PATH, _SIGNATURE = 3.0, 1.5, 1.0, 0.5
_STOPS = {"quick": 8, "standard": 13, "deep": 21}


class QuestionError(ValueError):
    """The question cannot be answered from this repository."""


def stem(word: str) -> str:
    """A deliberately small stemmer so "orders" matches `order` and "paying" matches `pay`."""
    w = word.lower()
    for suffix, keep in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if len(w) > len(suffix) + 2 and w.endswith(suffix) and not w.endswith("ss"):
            w = w[: -len(suffix)] + keep
            break
    # "save", "saved" and "saves" must meet in the same place.
    return w[:-1] if len(w) > 3 and w.endswith("e") else w


def question_terms(question: str) -> list[str]:
    """Content words of a question, stemmed, without duplicates, in the order asked."""
    seen: dict[str, None] = {}
    for word in _WORD.findall(question):
        if word.lower() in _STOPWORDS or len(word) < 2:
            continue
        seen.setdefault(stem(word), None)
    return list(seen)


def _stems(*texts: str) -> set[str]:
    return {stem(w) for text in texts for w in _WORD.findall(text)}


@dataclass(frozen=True)
class _Match:
    score: float
    terms: tuple[str, ...]


def _match(entry: SymbolEntry, terms: list[str]) -> _Match | None:
    sym = entry.symbol
    name = _stems(sym.name)
    owner = _stems(sym.parent) if sym.parent else set()
    path = _stems(*entry.path.rsplit(".", 1)[0].split("/"))
    signature = _stems(sym.signature)
    score = 0.0
    hit: list[str] = []
    for term in terms:
        got = (
            _NAME
            if term in name
            else _OWNER
            if term in owner
            else _PATH
            if term in path
            else _SIGNATURE
            if term in signature
            else 0.0
        )
        if got:
            score += got
            hit.append(term)
    if not hit:
        return None
    # Matching several distinct words of the question beats matching one word strongly.
    return _Match(score * (1 + len(hit) / len(terms)), tuple(hit))


def plan_question_tour(planner: Planner, question: str, *, repo: str) -> Tour:
    """Plan a tour of the code most relevant to ``question``; raises :class:`QuestionError`."""
    asked = question.strip()
    terms = question_terms(asked)
    if not terms:
        raise QuestionError(
            "the question has no searchable words; ask about something in the code, "
            'for example "how does checkout work?"'
        )
    code, ranking = planner.code, planner.ranking
    wanted = (
        SymbolKind.FUNCTION,
        SymbolKind.METHOD,
        *CLASS_LIKE,
    )

    def eligible(entry: SymbolEntry) -> bool:
        return (
            entry.path not in ranking.excluded
            and entry.symbol.name not in _TRIVIAL_NAMES
            and entry.symbol.kind in wanted
        )

    matches: dict[str, _Match] = {}
    for candidate in code.table:
        scored = _match(candidate, terms) if eligible(candidate) else None
        if scored is not None:
            matches[candidate.id] = scored
    if not matches:
        raise QuestionError(
            f"nothing in the code matches {', '.join(repr(t) for t in terms)}; "
            "try the words the code itself uses (names of functions, classes or files)"
        )

    def rank_key(sid: str) -> tuple[float, float, str]:
        return (-matches[sid].score, -planner.score(sid), sid)

    seeds = sorted(matches, key=rank_key)[:_SEEDS]
    relevance: dict[str, float] = {sid: matches[sid].score for sid in matches}
    related_to: dict[str, str] = {}
    for seed in seeds:
        neighbours = [o.dst for o in planner.index.out.get(seed, ())]
        neighbours += sorted(planner.index.incoming.get(seed, ()))
        for other in neighbours:
            neighbour = code.table.get(other)
            if neighbour is None or not eligible(neighbour) or other == seed:
                continue
            if other not in matches:
                relevance[other] = relevance.get(other, 0.0) + _PROPAGATION * matches[seed].score
                related_to.setdefault(other, seed)
    # Importance only breaks ties between equally relevant symbols; it never outranks relevance.
    ordered = sorted(relevance, key=lambda s: (-relevance[s], -planner.score(s), s))
    limit = _STOPS[planner.depth.value]
    chosen = ordered[:limit]

    sequence = _caller_first(chosen, planner, relevance)
    entry_for = _entries_by_symbol(planner)
    entry_stops: list[Stop] = []
    flow_stops: list[Stop] = []
    previous: str | None = None
    for number, sid in enumerate(sequence, start=1):
        target = code.table.get(sid)
        if target is None:
            continue
        hit = matches.get(sid)
        if hit is not None:
            role = f"match · {', '.join(hit.terms)}"
        else:
            seed_entry = code.table.get(related_to.get(sid, ""))
            role = (
                f"related · connected to {seed_entry.symbol.qualified_name}"
                if seed_entry
                else "related"
            )
        as_entry = entry_for.get(sid)
        ref = (
            EntryRef(kind=as_entry.kind, framework=as_entry.framework, label=as_entry.label)
            if as_entry
            else None
        )
        stop = planner.stop(number, target, role, previous, ref)
        (entry_stops if as_entry else flow_stops).append(stop)
        previous = sid
    # Entry stops lead the tour, so renumber after the split.
    stops = [*entry_stops, *flow_stops]
    stops = [s.model_copy(update={"number": i}) for i, s in enumerate(stops, start=1)]
    entry_stops, flow_stops = stops[: len(entry_stops)], stops[len(entry_stops) :]
    quoted = f"“{asked}”"
    chapters: list[Chapter] = []
    if entry_stops:
        chapters.append(
            Chapter(
                kind=ChapterKind.ENTRY,
                title=f"Where {quoted} starts",
                summary=Narration(
                    summary=f"Entry points that lead into {quoted}: "
                    f"{', '.join(f'`{s.name}`' for s in entry_stops)}.",
                    source="template",
                ),
                stops=tuple(entry_stops),
            )
        )
    if flow_stops:
        chapters.append(
            Chapter(
                kind=ChapterKind.FLOW,
                title=f"How {quoted} plays out",
                summary=Narration(
                    summary=f"Code matching {', '.join(f'`{t}`' for t in terms)} and what it "
                    f"calls or is called by, callers first: "
                    f"{' → '.join(f'`{s.name}`' for s in flow_stops)}.",
                    source="template",
                ),
                stops=tuple(flow_stops),
            )
        )
    return Tour(
        schema_version=SCHEMA_VERSION,
        repo=repo,
        depth=planner.depth,
        stats=TourStats(
            files=len(code.table.files()),
            symbols=len(code.table),
            entry_points=len(planner.entries),
            stops=len(stops),
        ),
        chapters=tuple(chapters),
    )


def _entries_by_symbol(planner: Planner) -> dict[str, EntryPoint]:
    found: dict[str, EntryPoint] = {}
    for entry in planner.entries:
        target = planner.entry_target(entry)
        if target is not None:
            found.setdefault(target.id, entry)
    return found


def _caller_first(chosen: list[str], planner: Planner, relevance: dict[str, float]) -> list[str]:
    """Order stops so a caller precedes what it calls; cycles break on relevance."""
    members = set(chosen)
    callees: dict[str, set[str]] = defaultdict(set)
    indegree = {sid: 0 for sid in chosen}
    for sid in chosen:
        for out in planner.index.out.get(sid, ()):
            if out.dst in members and out.dst != sid and out.dst not in callees[sid]:
                callees[sid].add(out.dst)
                indegree[out.dst] += 1
    heap = [(-relevance[s], s) for s in chosen if indegree[s] == 0]
    heapq.heapify(heap)
    done: list[str] = []
    placed: set[str] = set()
    while len(done) < len(chosen):
        if not heap:
            # Every remaining node sits on a cycle: start with the most relevant one.
            rest = min((s for s in chosen if s not in placed), key=lambda s: (-relevance[s], s))
            heapq.heappush(heap, (-relevance[rest], rest))
        _, sid = heapq.heappop(heap)
        if sid in placed:
            continue
        placed.add(sid)
        done.append(sid)
        for nxt in sorted(callees[sid]):
            indegree[nxt] -= 1
            if indegree[nxt] <= 0 and nxt not in placed:
                heapq.heappush(heap, (-relevance[nxt], nxt))
    return done
