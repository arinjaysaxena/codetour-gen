"""The whole analysis, end to end: scan, parse, resolve, detect, rank and plan."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from codetour.entry import EntryPoint, detect_entry_points
from codetour.graph import CodeGraph, RepoIndex, SymbolTable, build_graph
from codetour.narrate import ChatClient, NarrationReport, narrate_tour
from codetour.parse import ParseOutcome, parse_repo
from codetour.plan import Depth, Planner, Tour, plan_question_tour, plan_tour
from codetour.rank import Ranking, git_churn, rank_repo
from codetour.scan import ScanLimits, ScanResult, scan_repo
from codetour.scan.walker import IGNORED_DIRS

_DOC_LIMIT_BYTES = 200_000
_MAX_DOCS = 60


@dataclass(frozen=True)
class Analysis:
    root: Path
    scan: ScanResult
    parsed: ParseOutcome
    code: CodeGraph
    entries: list[EntryPoint]
    ranking: Ranking

    def read(self, relative: str) -> str:
        return (self.root / relative).read_text(encoding="utf-8", errors="replace")


def _walk(root: Path, accept: Callable[[str, str], bool]) -> list[Path]:
    found: list[Path] = []
    for current, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS and not d.startswith("."))
        for name in sorted(names):
            rel = (Path(current) / name).relative_to(root).as_posix()
            if accept(rel, name):
                found.append(root / rel)
    return found


def read_docs(root: Path) -> list[str]:
    """README and Markdown under ``docs/``: what the authors say matters."""

    def is_doc(rel: str, name: str) -> bool:
        lower = name.lower()
        return lower.endswith((".md", ".rst")) and (
            ("/" not in rel and lower.startswith("readme")) or rel.startswith("docs/")
        )

    texts: list[str] = []
    for path in _walk(root, is_doc)[:_MAX_DOCS]:
        try:
            if path.stat().st_size <= _DOC_LIMIT_BYTES:
                texts.append(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    return texts


def analyse(
    root: str | Path,
    *,
    max_files: int = 5000,
    workers: int | None = None,
    cache_dir: Path | None = None,
    use_git: bool = True,
) -> Analysis:
    """Run the static analysis on a repository directory."""
    base = Path(root).resolve()
    scanned = scan_repo(base, ScanLimits(max_files=max_files))
    parsed = parse_repo(base, scanned.files, cache_dir=cache_dir, workers=workers)
    index = RepoIndex.from_repo(base, [p.path for p in parsed.parses])
    code = build_graph(parsed.parses, index, SymbolTable(parsed.parses))

    def read(rel: str) -> str:
        return (base / rel).read_text(encoding="utf-8", errors="replace")

    manifests = {
        p.relative_to(base).as_posix(): p.read_text(encoding="utf-8", errors="replace")
        for p in _walk(base, lambda _rel, name: name == "package.json")
    }
    entries = detect_entry_points(parsed.parses, read, manifests)
    ranking = rank_repo(
        code,
        churn=git_churn(base) if use_git else None,
        docs=read_docs(base),
        read=read,
    )
    return Analysis(base, scanned, parsed, code, entries, ranking)


def build_tour(analysis: Analysis, depth: Depth = Depth.STANDARD) -> Tour:
    return plan_tour(
        analysis.code,
        analysis.ranking,
        analysis.entries,
        analysis.read,
        repo=analysis.root.name,
        depth=depth,
    )


def build_question_tour(analysis: Analysis, question: str, depth: Depth = Depth.STANDARD) -> Tour:
    """A tour of the code answering ``question``; ``QuestionError`` when nothing matches."""
    planner = Planner(analysis.code, analysis.ranking, analysis.entries, analysis.read, depth)
    return plan_question_tour(planner, question, repo=analysis.root.name)


def tell_tour(
    analysis: Analysis,
    depth: Depth = Depth.STANDARD,
    client: ChatClient | None = None,
    question: str | None = None,
) -> tuple[Tour, NarrationReport]:
    """Plan the tour and narrate it: with the model when given, else from graph facts.

    With ``question`` the tour is the code that answers it instead of the general overview.
    """
    planned = (
        build_question_tour(analysis, question, depth)
        if question is not None
        else build_tour(analysis, depth)
    )
    return narrate_tour(planned, analysis.code, analysis.read, client)
