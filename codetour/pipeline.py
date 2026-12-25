"""The whole analysis, end to end: scan, parse, resolve, detect, rank and plan."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from codetour.entry import EntryPoint, detect_entry_points
from codetour.gitdiff import changed_lines
from codetour.graph import CodeGraph, RepoIndex, SymbolTable, build_graph
from codetour.narrate import (
    ChatClient,
    NarrationCache,
    NarrationReport,
    client_identity,
    narrate_tour,
)
from codetour.parse import ParseOutcome, parse_repo
from codetour.plan import (
    Depth,
    DiffSummary,
    Planner,
    Tour,
    plan_diff_tour,
    plan_question_tour,
    plan_tour,
)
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
    name: str = ""
    """The repository name shown in tours; the directory name unless overridden."""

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
    exclude: tuple[str, ...] = (),
    include: tuple[str, ...] = (),
    workers: int | None = None,
    cache_dir: Path | None = None,
    use_git: bool = True,
    name: str | None = None,
) -> Analysis:
    """Run the static analysis on a repository directory.

    ``name`` replaces the directory name as the repository name in tours (it must not be blank).
    """
    if name is not None and not name.strip():
        raise ValueError("the repository name must not be blank")
    base = Path(root).resolve()
    scanned = scan_repo(base, ScanLimits(max_files=max_files, exclude=exclude, include=include))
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
    return Analysis(
        base, scanned, parsed, code, entries, ranking, name.strip() if name else base.name
    )


def build_tour(analysis: Analysis, depth: Depth = Depth.STANDARD) -> Tour:
    return plan_tour(
        analysis.code,
        analysis.ranking,
        analysis.entries,
        analysis.read,
        repo=analysis.name or analysis.root.name,
        depth=depth,
    )


def build_question_tour(analysis: Analysis, question: str, depth: Depth = Depth.STANDARD) -> Tour:
    """A tour of the code answering ``question``; ``QuestionError`` when nothing matches."""
    planner = Planner(analysis.code, analysis.ranking, analysis.entries, analysis.read, depth)
    return plan_question_tour(planner, question, repo=analysis.name or analysis.root.name)


def build_diff_tour(
    analysis: Analysis, base: str, depth: Depth = Depth.STANDARD
) -> tuple[Tour, DiffSummary]:
    """A tour of what the working tree changes relative to ``base``.

    Raises ``GitError`` when ``base`` cannot be resolved and ``NoChangesError`` when the diff
    touches no function or class.
    """
    planner = Planner(analysis.code, analysis.ranking, analysis.entries, analysis.read, depth)
    changes = changed_lines(analysis.root, base)
    return plan_diff_tour(planner, changes, repo=analysis.name or analysis.root.name, base=base)


def tell_tour(
    analysis: Analysis,
    depth: Depth = Depth.STANDARD,
    client: ChatClient | None = None,
    question: str | None = None,
    *,
    base: str | None = None,
    cache_dir: Path | None = None,
) -> tuple[Tour, NarrationReport]:
    """Plan the tour and narrate it: with the model when given, else from graph facts.

    With ``cache_dir`` model replies are kept there and reused for stops whose prompt is unchanged.

    With ``question`` the tour is the code that answers it; with ``base`` it is what changed
    since that revision. Both replace the general overview.
    """
    if base is not None:
        planned, _ = build_diff_tour(analysis, base, depth)
    elif question is not None:
        planned = build_question_tour(analysis, question, depth)
    else:
        planned = build_tour(analysis, depth)
    cache = (
        NarrationCache(cache_dir, client_identity(client))
        if cache_dir is not None and client is not None
        else None
    )
    return narrate_tour(planned, analysis.code, analysis.read, client, cache)
