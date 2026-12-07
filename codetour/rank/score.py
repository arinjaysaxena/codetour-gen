"""Combine PageRank, fan-in, git churn and documentation mentions into one importance score."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

import networkx as nx

from codetour.graph.build import CodeGraph, EdgeKind
from codetour.graph.models import Confidence
from codetour.rank.docs import count_mentions
from codetour.rank.exclude import exclusion_reason
from codetour.rank.pagerank import pagerank


@dataclass(frozen=True)
class Weights:
    pagerank: float = 0.45
    fan_in: float = 0.20
    churn: float = 0.20
    docs: float = 0.15

    def total(self) -> float:
        return self.pagerank + self.fan_in + self.churn + self.docs


@dataclass(frozen=True)
class Importance:
    """Components are normalised to 0..1 across the ranked set; ``score`` is their weighted sum."""

    score: float
    pagerank: float
    fan_in: float
    churn: float
    docs: float


@dataclass(frozen=True)
class RankedFile:
    path: str
    importance: Importance
    fan_in_files: int
    doc_mentions: int

    @property
    def score(self) -> float:
        return self.importance.score


@dataclass(frozen=True)
class RankedSymbol:
    id: str
    path: str
    name: str
    importance: Importance
    fan_in_files: int
    doc_mentions: int

    @property
    def score(self) -> float:
        return self.importance.score


@dataclass(frozen=True)
class Ranking:
    files: tuple[RankedFile, ...]
    symbols: tuple[RankedSymbol, ...]
    excluded: Mapping[str, str]  # path -> reason

    def top_files(self, n: int) -> list[RankedFile]:
        return list(self.files[:n])

    def top_symbols(self, n: int) -> list[RankedSymbol]:
        return list(self.symbols[:n])

    def score_of(self, node_id: str) -> float:
        for f in self.files:
            if f.path == node_id:
                return f.score
        for s in self.symbols:
            if s.id == node_id:
                return s.score
        return 0.0


_CONFIDENCE_FLOOR = {Confidence.LOW: 0, Confidence.MEDIUM: 1, Confidence.HIGH: 2}
_USE_EDGES = frozenset(
    {EdgeKind.CALL, EdgeKind.EXTENDS, EdgeKind.IMPLEMENTS, EdgeKind.INSTANTIATE, EdgeKind.IMPORT}
)


def _normalise(values: Mapping[str, float]) -> dict[str, float]:
    top = max(values.values(), default=0.0)
    if top <= 0:
        return dict.fromkeys(values, 0.0)
    return {k: v / top for k, v in values.items()}


def _importance(
    key: str,
    pr: Mapping[str, float],
    fan: Mapping[str, float],
    churn: Mapping[str, float],
    docs: Mapping[str, float],
    w: Weights,
) -> Importance:
    parts = (pr.get(key, 0.0), fan.get(key, 0.0), churn.get(key, 0.0), docs.get(key, 0.0))
    total = w.total()
    score = (
        parts[0] * w.pagerank + parts[1] * w.fan_in + parts[2] * w.churn + parts[3] * w.docs
    ) / total
    return Importance(round(score, 6), *(round(p, 6) for p in parts))


def rank_repo(
    code: CodeGraph,
    churn: Mapping[str, float] | None = None,
    docs: Iterable[str] = (),
    read: Callable[[str], str] | None = None,
    weights: Weights | None = None,
    min_confidence: Confidence = Confidence.MEDIUM,
) -> Ranking:
    """Rank the files and symbols of a repository by how much a newcomer should care.

    Test, generated and vendored files are removed *before* scoring, so they neither appear in
    the result nor lend importance to what they call. ``read`` gives file text so generated-code
    banners can be recognised. Ties break on the id, so the order is deterministic.
    """
    w = weights or Weights()
    churn = churn or {}
    excluded: dict[str, str] = {}
    for path in code.table.files():
        reason = exclusion_reason(path, read(path) if read else None)
        if reason:
            excluded[path] = reason
    kept_files = [p for p in code.table.files() if p not in excluded]
    kept = set(kept_files)

    floor = _CONFIDENCE_FLOOR[min_confidence]
    file_graph: nx.DiGraph[str] = nx.DiGraph()
    file_graph.add_nodes_from(kept_files)
    symbol_graph: nx.DiGraph[str] = nx.DiGraph()
    file_fan: dict[str, set[str]] = defaultdict(set)
    symbol_fan: dict[str, set[str]] = defaultdict(set)
    for entry in code.table:
        if entry.path in kept:
            symbol_graph.add_node(entry.id)
    for src, dst, data in code.graph.edges(data=True):
        if data["kind"] not in _USE_EDGES or _CONFIDENCE_FLOOR[data["confidence"]] < floor:
            continue
        a, b = src.split("::", 1)[0], dst.split("::", 1)[0]
        if a == b or a not in kept or b not in kept:
            continue
        weight = file_graph.get_edge_data(a, b, {"weight": 0})["weight"] + 1
        file_graph.add_edge(a, b, weight=weight)
        file_fan[b].add(a)
        if "::" in dst:
            symbol_fan[dst].add(a)
        if "::" in src and "::" in dst:
            w_sym = symbol_graph.get_edge_data(src, dst, {"weight": 0})["weight"] + 1
            symbol_graph.add_edge(src, dst, weight=w_sym)

    doc_list = list(docs)
    names = [e.symbol.name for e in code.table if e.path in kept]
    by_path, by_name = count_mentions(doc_list, kept_files, names)

    file_pr = _normalise(pagerank(file_graph))
    file_fan_n = _normalise({p: float(len(file_fan[p])) for p in kept_files})
    file_churn = _normalise({p: churn.get(p, 0.0) for p in kept_files})
    file_docs = _normalise({p: float(by_path.get(p, 0)) for p in kept_files})
    files = [
        RankedFile(
            p,
            _importance(p, file_pr, file_fan_n, file_churn, file_docs, w),
            len(file_fan[p]),
            by_path.get(p, 0),
        )
        for p in kept_files
    ]

    entries = {e.id: e for e in code.table if e.path in kept}
    sym_pr = _normalise(pagerank(symbol_graph))
    sym_fan = _normalise({i: float(len(symbol_fan[i])) for i in entries})
    sym_churn = _normalise({i: file_churn.get(e.path, 0.0) for i, e in entries.items()})
    sym_docs = _normalise({i: float(by_name.get(e.symbol.name, 0)) for i, e in entries.items()})
    symbols = [
        RankedSymbol(
            i,
            e.path,
            e.symbol.name,
            _importance(i, sym_pr, sym_fan, sym_churn, sym_docs, w),
            len(symbol_fan[i]),
            by_name.get(e.symbol.name, 0),
        )
        for i, e in entries.items()
    ]
    files.sort(key=lambda f: (-f.score, f.path))
    symbols.sort(key=lambda s: (-s.score, s.id))
    return Ranking(tuple(files), tuple(symbols), dict(sorted(excluded.items())))
