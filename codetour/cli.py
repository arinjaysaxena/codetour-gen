"""Command line interface."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Annotated, Any

import networkx as nx
import typer

from codetour import __version__
from codetour.entry.models import EntryKind
from codetour.export import (
    SiteNotFoundError,
    ViewerNotBuiltError,
    find_tour_files,
    github_annotation,
    junit_report,
    make_bundle,
    make_server,
    relocate_tour_file,
    sarif_report,
    summary_markdown,
    tour_to_markdown,
    verify_tours,
    write_codetour,
    write_markdown,
    write_site,
)
from codetour.gitdiff import GitError
from codetour.graph.build import EdgeKind
from codetour.graph.models import Confidence
from codetour.narrate import ChatClient, NarrationReport, OpenAICompatClient
from codetour.parse import parse_repo
from codetour.parse.models import SymbolKind
from codetour.pipeline import Analysis, analyse, build_tour, tell_tour
from codetour.plan import (
    DEFAULT_TOLERANCE,
    DEFAULT_TOP,
    Depth,
    NoChangesError,
    QuestionError,
    Tour,
    TourQuality,
    format_quality,
    gate_failures,
    measure_tour,
    quality_annotation,
    quality_junit,
    quality_markdown,
    quality_sarif,
)
from codetour.rank.exclude import is_excluded
from codetour.rank.score import RankedFile
from codetour.scan import ScanLimits, SkipReason, scan_repo
from codetour.watch import Changes, snapshot
from codetour.watch import watch as watch_changes

app = typer.Typer(
    help="Guided tours of a code repository, built from static analysis.",
    no_args_is_help=True,
    add_completion=False,
)


IncludeOption = Annotated[
    list[str] | None,
    typer.Option(
        "--include",
        help="Keep only files matching this gitignore-style pattern, e.g. 'services/api/' "
        "(repeatable; applied after --exclude).",
    ),
]

ExcludeOption = Annotated[
    list[str] | None,
    typer.Option(
        "--exclude",
        help="Skip files matching this gitignore-style pattern (repeatable; see .codetourignore).",
    ),
]


def _name_callback(value: str | None) -> str | None:
    if value is not None and not value.strip():
        raise typer.BadParameter("the repository name must not be blank")
    return value


NameOption = Annotated[
    str | None,
    typer.Option(
        "--name",
        callback=_name_callback,
        help="Repository name shown in the tour (default: the directory name, which is "
        "often meaningless in CI checkouts).",
    ),
]


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"codetour {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version_callback, is_eager=True, help="Show version."),
    ] = False,
) -> None:
    """codetour command group."""


def _tell(
    analysis: Analysis,
    depth: Depth,
    client: ChatClient | None,
    question: str | None,
    base: str | None = None,
    cache_dir: Path | None = None,
) -> tuple[Tour, NarrationReport]:
    """Plan and narrate the tour; bad input is a clean error, not a traceback."""
    if question is not None and base is not None:
        typer.echo("error: use either --question or --base, not both", err=True)
        raise typer.Exit(2)
    try:
        return tell_tour(analysis, depth, client, question, base=base, cache_dir=cache_dir)
    except (QuestionError, NoChangesError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    except GitError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from error


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="Repository directory to scan.")] = Path("."),
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """List the supported source files the engine would analyse."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    result = scan_repo(
        path,
        ScanLimits(
            max_files=max_files,
            exclude=tuple(exclude or ()),
            include=tuple(include or ()),
        ),
    )
    by_language = {lang.value: n for lang, n in result.count_by_language().items()}
    if json_output:
        payload = {
            "files": [f.path for f in result.files],
            "languages": by_language,
            "truncated": result.truncated,
            "skipped": {r.value: result.skipped_count(r) for r in SkipReason},
        }
        typer.echo(json.dumps(payload, indent=2))
        return
    summary = ", ".join(f"{n} {lang}" for lang, n in by_language.items()) or "no supported files"
    typer.echo(f"{len(result.files)} files ({summary})")
    if result.truncated:
        typer.echo(
            f"warning: stopped at --max-files {max_files}; later files were not scanned", err=True
        )


@app.command()
def stats(
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    workers: Annotated[
        int | None, typer.Option(min=1, help="Parser processes (default: CPU count, max 8).")
    ] = None,
    cache_dir: Annotated[
        Path | None,
        typer.Option(help="Parse cache directory (default: <path>/.codetour/cache)."),
    ] = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """Parse the repository and report how many symbols and references were found."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    scanned = scan_repo(
        path,
        ScanLimits(
            max_files=max_files,
            exclude=tuple(exclude or ()),
            include=tuple(include or ()),
        ),
    )
    cache = None if no_cache else (cache_dir or path / ".codetour" / "cache")
    started = time.perf_counter()
    outcome = parse_repo(path, scanned.files, cache_dir=cache, workers=workers)
    elapsed = time.perf_counter() - started
    if json_output:
        per_language: dict[str, dict[str, int]] = {}
        for parsed in sorted(outcome.parses, key=lambda p: p.language.value):
            entry = per_language.setdefault(
                parsed.language.value, {"files": 0, "symbols": 0, "references": 0}
            )
            entry["files"] += 1
            entry["symbols"] += len(parsed.symbols)
            entry["references"] += len(parsed.references)
        payload = {
            "files": len(outcome.parses),
            "symbols": outcome.symbol_count,
            "references": outcome.reference_count,
            "languages": per_language,
            "syntax_error_files": sorted(p.path for p in outcome.parses if p.has_syntax_errors),
            "failures": [{"path": f.path, "message": f.message} for f in outcome.failures],
            "truncated": scanned.truncated,
            "cache": {"hits": outcome.cache_hits, "misses": outcome.cache_misses},
            "seconds": round(elapsed, 3),
        }
        typer.echo(json.dumps(payload, indent=2))
        return
    languages = ", ".join(lang.value for lang in scanned.count_by_language()) or "none"
    typer.echo(
        f"Parsed {len(outcome.parses)} files ({languages}) in {elapsed:.1f}s · "
        f"{outcome.symbol_count:,} symbols · {outcome.reference_count:,} references"
    )
    broken = sum(1 for p in outcome.parses if p.has_syntax_errors)
    if broken:
        typer.echo(f"{broken} files had syntax errors and were parsed partially", err=True)
    for failure in outcome.failures:
        typer.echo(f"warning: {failure.path}: {failure.message}", err=True)
    if scanned.truncated:
        typer.echo(
            f"warning: stopped at --max-files {max_files}; later files were not scanned", err=True
        )


@app.command()
def entries(
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    kind: Annotated[
        list[EntryKind] | None,
        typer.Option("--kind", help="Only list entry points of this kind (repeatable)."),
    ] = None,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """List the entry points found: programs, CLIs, HTTP routes, UI roots and jobs."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )
    wanted = set(kind or ())
    found = sorted(
        (e for e in analysis.entries if not wanted or e.kind in wanted),
        key=lambda e: (e.kind.value, e.path, e.line, e.label),
    )
    if json_output:
        typer.echo(json.dumps([e.model_dump(mode="json") for e in found], indent=2))
        return
    if not found:
        typer.echo("No entry points found.")
        return
    for entry in found:
        typer.echo(
            f"{entry.kind.value:<8} {entry.path}:{entry.line}  {entry.label}  [{entry.framework}]"
        )
    typer.echo(f"{len(found)} entry points")


@app.command()
def ranking(
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    files: Annotated[bool, typer.Option("--files", help="Rank files instead of symbols.")] = False,
    top: Annotated[int, typer.Option(min=1, help="How many entries to list.")] = 20,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """List the most important symbols (or files) with the score components behind the order."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=True,
    )
    ranked = analysis.ranking.top_files(top) if files else analysis.ranking.top_symbols(top)
    rows = [
        {
            "id": item.path if isinstance(item, RankedFile) else item.id,
            "path": item.path,
            "score": round(item.score, 4),
            "pagerank": round(item.importance.pagerank, 4),
            "fan_in": round(item.importance.fan_in, 4),
            "churn": round(item.importance.churn, 4),
            "docs": round(item.importance.docs, 4),
            "fan_in_files": item.fan_in_files,
            "doc_mentions": item.doc_mentions,
        }
        for item in ranked
    ]
    if json_output:
        typer.echo(json.dumps(rows, indent=2))
        return
    if not rows:
        typer.echo("Nothing ranked.")
        return
    typer.echo(
        f"{'score':>6} {'rank':>6} {'fan-in':>6} {'churn':>6} {'docs':>6}  "
        f"{'file' if files else 'symbol'}"
    )
    for row in rows:
        typer.echo(
            f"{row['score']:>6.3f} {row['pagerank']:>6.3f} {row['fan_in']:>6.3f} "
            f"{row['churn']:>6.3f} {row['docs']:>6.3f}  {row['id']}"
        )


@app.command()
def callers(
    symbol: Annotated[
        str,
        typer.Argument(
            help="Symbol to look up: its id (path::Qualified.name), qualified name or simple name."
        ),
    ],
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    min_confidence: Annotated[
        Confidence, typer.Option("--min-confidence", help="Weakest link to show.")
    ] = Confidence.MEDIUM,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """Show who calls a symbol and what it calls, with the line and confidence of each link."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )
    matches = [
        e for e in analysis.code.table if symbol in (e.id, e.symbol.qualified_name, e.symbol.name)
    ]
    if not matches:
        typer.echo(f"error: no symbol matches {symbol!r}", err=True)
        raise typer.Exit(1)
    calls = analysis.code.edges(EdgeKind.CALL, min_confidence)
    report: list[dict[str, Any]] = []
    for entry in sorted(matches, key=lambda e: e.id):
        report.append(
            {
                "id": entry.id,
                "path": entry.path,
                "line": entry.symbol.start_line,
                "kind": entry.symbol.kind.value,
                "callers": [
                    {"id": src, "line": line, "confidence": conf.value}
                    for src, dst, _, conf, line in calls
                    if dst == entry.id
                ],
                "callees": [
                    {"id": dst, "line": line, "confidence": conf.value}
                    for src, dst, _, conf, line in calls
                    if src == entry.id
                ],
            }
        )
    if json_output:
        typer.echo(json.dumps(report, indent=2))
        return
    for item in report:
        typer.echo(f"{item['id']}  ({item['kind']}, {item['path']}:{item['line']})")
        for label, links in (("called by", item["callers"]), ("calls", item["callees"])):
            typer.echo(f"  {label}:" + ("" if links else " nothing"))
            for link in links:
                typer.echo(f"    {link['id']}  line {link['line']}  [{link['confidence']}]")


@app.command()
def unused(
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    methods: Annotated[
        bool,
        typer.Option(
            "--methods", help="Also list methods (calls through objects are often unresolved)."
        ),
    ] = False,
    check: Annotated[
        bool, typer.Option("--check", help="Exit 1 when unused symbols are found (for CI).")
    ] = False,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """List functions and classes that nothing in the repository calls, builds or extends.

    Entry-point handlers, decorated symbols, dunder names and `main` are left out, as are tests,
    generated and vendored files. Uses and imports the analysis cannot see (reflection, dynamic
    dispatch, other repositories) are not counted, so treat the list as candidates to check.
    """
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )
    used = {
        dst
        for _, dst, kind, _, _ in analysis.code.edges(min_confidence=Confidence.LOW)
        if kind is not EdgeKind.IMPORT
    }
    handlers = {(e.path, e.symbol) for e in analysis.entries if e.symbol}
    found: list[dict[str, Any]] = []
    for entry in analysis.code.table:
        symbol = entry.symbol
        if symbol.kind is SymbolKind.METHOD and not methods:
            continue
        if (
            entry.id in used
            or symbol.decorators
            or symbol.name == "main"
            or (symbol.name.startswith("__") and symbol.name.endswith("__"))
            or (entry.path, symbol.qualified_name) in handlers
            or is_excluded(entry.path)
        ):
            continue
        found.append(
            {
                "id": entry.id,
                "path": entry.path,
                "line": symbol.start_line,
                "kind": symbol.kind.value,
                "exported": symbol.exported,
            }
        )
    found.sort(
        key=lambda r: (str(r["path"]), r["line"] if isinstance(r["line"], int) else 0, str(r["id"]))
    )
    if json_output:
        typer.echo(json.dumps(found, indent=2))
    elif not found:
        typer.echo("No unused symbols found.")
    else:
        for row in found:
            note = "exported" if row["exported"] else "private"
            typer.echo(f"{row['path']}:{row['line']}  {row['id']}  [{row['kind']}, {note}]")
        typer.echo(f"{len(found)} symbols with no callers, instantiations or subclasses")
    if check and found:
        raise typer.Exit(1)


@app.command(name="imports")
def imports_(
    file: Annotated[str, typer.Argument(help="File to look up, relative to the repository.")],
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    min_confidence: Annotated[
        Confidence, typer.Option("--min-confidence", help="Weakest import to show.")
    ] = Confidence.MEDIUM,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """Show which files a file imports and which files import it, with line and confidence."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    target = file.replace("\\", "/").removeprefix("./")
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )
    imports: dict[str, dict[str, Any]] = {}
    imported_by: dict[str, dict[str, Any]] = {}
    for src, dst, _, conf, line in analysis.code.edges(EdgeKind.IMPORT, min_confidence):
        a, b = src.split("::", 1)[0], dst.split("::", 1)[0]
        if a == b:
            continue
        if a == target:
            imports.setdefault(b, {"path": b, "line": line, "confidence": conf.value})
        elif b == target:
            imported_by.setdefault(a, {"path": a, "line": line, "confidence": conf.value})
    known = any(e.path == target for e in analysis.code.table)
    if not (known or imports or imported_by):
        typer.echo(f"error: no analysed file named {target!r}", err=True)
        raise typer.Exit(1)
    report: dict[str, Any] = {
        "path": target,
        "imports": sorted(imports.values(), key=lambda i: i["path"]),
        "imported_by": sorted(imported_by.values(), key=lambda i: i["path"]),
    }
    if json_output:
        typer.echo(json.dumps(report, indent=2))
        return
    typer.echo(target)
    for label, links in (("imports", report["imports"]), ("imported by", report["imported_by"])):
        typer.echo(f"  {label}:" + ("" if links else " nothing"))
        for link in links:
            typer.echo(f"    {link['path']}  line {link['line']}  [{link['confidence']}]")


@app.command()
def orphans(
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    check: Annotated[
        bool, typer.Option("--check", help="Exit 1 when orphan files are found (for CI).")
    ] = False,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """List files that no other file imports, calls into, builds or extends.

    Files holding an entry point, package markers (`__init__.py`, `__main__.py`), `conftest.py`,
    tests, generated and vendored files are left out. Loading by path, reflection or another
    repository is not seen, so treat the list as candidates for dead files.
    """
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )
    reached = set()
    for src, dst, _, _, _ in analysis.code.edges(min_confidence=Confidence.LOW):
        a, b = src.split("::", 1)[0], dst.split("::", 1)[0]
        if a != b:
            reached.add(b)
    entry_files = {e.path for e in analysis.entries}
    skipped = {"__init__.py", "__main__.py", "conftest.py"}
    symbols: dict[str, int] = {}
    for entry in analysis.code.table:
        symbols[entry.path] = symbols.get(entry.path, 0) + 1
    found = [
        {"path": file, "symbols": count}
        for file, count in sorted(symbols.items())
        if file not in reached
        and file not in entry_files
        and file.rsplit("/", 1)[-1] not in skipped
        and not is_excluded(file)
    ]
    if json_output:
        typer.echo(json.dumps(found, indent=2))
    elif not found:
        typer.echo("No orphan files found.")
    else:
        for row in found:
            typer.echo(f"{row['path']}  [{row['symbols']} symbols]")
        typer.echo(f"{len(found)} files that nothing else uses")
    if check and found:
        raise typer.Exit(1)


@app.command()
def outline(
    file: Annotated[str, typer.Argument(help="File to outline, relative to the repository.")],
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """List the symbols a file defines, in source order, with lines, kind and caller counts."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    target = file.replace("\\", "/").removeprefix("./")
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )
    entries = [e for e in analysis.code.table if e.path == target]
    if not entries:
        typer.echo(f"error: no symbols found in {target!r}", err=True)
        raise typer.Exit(1)
    callers: dict[str, int] = {}
    for _, dst, kind, _, _ in analysis.code.edges(min_confidence=Confidence.MEDIUM):
        if kind is not EdgeKind.IMPORT:
            callers[dst] = callers.get(dst, 0) + 1
    rows = [
        {
            "id": e.id,
            "name": e.symbol.qualified_name,
            "kind": e.symbol.kind.value,
            "start_line": e.symbol.start_line,
            "end_line": e.symbol.end_line,
            "exported": e.symbol.exported,
            "signature": e.symbol.signature,
            "used_by": callers.get(e.id, 0),
        }
        for e in sorted(entries, key=lambda e: (e.symbol.start_line, e.id))
    ]
    if json_output:
        typer.echo(json.dumps({"path": target, "symbols": rows}, indent=2))
        return
    typer.echo(target)
    for row in rows:
        typer.echo(
            f"  {row['start_line']}-{row['end_line']}  {row['kind']}  {row['name']}"
            f"  [{'exported' if row['exported'] else 'private'}, used by {row['used_by']}]"
        )


@app.command()
def impact(
    symbol: Annotated[
        str,
        typer.Argument(
            help="Symbol to look up: its id (path::Qualified.name), qualified name or simple name."
        ),
    ],
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    depth: Annotated[
        int, typer.Option(min=1, max=20, help="How many hops away from the symbol to follow.")
    ] = 3,
    min_confidence: Annotated[
        Confidence, typer.Option("--min-confidence", help="Weakest link to follow.")
    ] = Confidence.MEDIUM,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """Show what a change to a symbol can reach: its direct and indirect callers, by distance."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )
    matches = sorted(
        (
            e
            for e in analysis.code.table
            if symbol in (e.id, e.symbol.qualified_name, e.symbol.name)
        ),
        key=lambda e: e.id,
    )
    if not matches:
        typer.echo(f"error: no symbol matches {symbol!r}", err=True)
        raise typer.Exit(1)
    users: dict[str, list[str]] = {}
    for src, dst, kind, _, _ in analysis.code.edges(min_confidence=min_confidence):
        if kind is not EdgeKind.IMPORT and src != dst:
            users.setdefault(dst, []).append(src)
    entry_points = {(e.path, e.symbol) for e in analysis.entries if e.symbol}
    by_id = {e.id: e for e in analysis.code.table}
    report: list[dict[str, Any]] = []
    for entry in matches:
        seen = {entry.id: 0}
        frontier = [entry.id]
        for distance in range(1, depth + 1):
            reached: list[str] = []
            for node in frontier:
                for user in users.get(node, ()):
                    if user not in seen:
                        seen[user] = distance
                        reached.append(user)
            frontier = reached
        affected = [
            {
                "id": node,
                "distance": distance,
                "path": node.split("::", 1)[0],
                "entry_point": (
                    node in by_id
                    and (by_id[node].path, by_id[node].symbol.qualified_name) in entry_points
                ),
            }
            for node, distance in sorted(seen.items(), key=lambda kv: (kv[1], kv[0]))
            if distance > 0
        ]
        report.append(
            {
                "id": entry.id,
                "path": entry.path,
                "line": entry.symbol.start_line,
                "depth": depth,
                "affected": affected,
                "files": sorted({a["path"] for a in affected}),
                "entry_points": [a["id"] for a in affected if a["entry_point"]],
            }
        )
    if json_output:
        typer.echo(json.dumps(report, indent=2))
        return
    for item in report:
        typer.echo(f"{item['id']}  ({item['path']}:{item['line']})")
        if not item["affected"]:
            typer.echo("  nothing depends on it")
            continue
        for node in item["affected"]:
            mark = "  [entry point]" if node["entry_point"] else ""
            typer.echo(f"  {'  ' * (node['distance'] - 1)}{node['distance']}  {node['id']}{mark}")
        typer.echo(
            f"  {len(item['affected'])} symbols in {len(item['files'])} files within "
            f"{item['depth']} hops, {len(item['entry_points'])} entry points"
        )


@app.command()
def route(
    source: Annotated[
        str,
        typer.Argument(
            help="Symbol to start at: its id (path::Qualified.name), qualified or simple name."
        ),
    ],
    target: Annotated[
        str, typer.Argument(help="Symbol the chain should reach, given the same ways.")
    ],
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    min_confidence: Annotated[
        Confidence, typer.Option("--min-confidence", help="Weakest link to follow.")
    ] = Confidence.MEDIUM,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """Show the shortest chain of calls, instantiations and subclassing between two symbols."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )

    def resolve(name: str) -> list[Any]:
        return sorted(
            (
                e
                for e in analysis.code.table
                if name in (e.id, e.symbol.qualified_name, e.symbol.name)
            ),
            key=lambda e: e.id,
        )

    starts, goals = resolve(source), resolve(target)
    for label, found, name in (("source", starts, source), ("target", goals, target)):
        if not found:
            typer.echo(f"error: no {label} symbol matches {name!r}", err=True)
            raise typer.Exit(1)
    nexts: dict[str, list[tuple[str, EdgeKind, int]]] = {}
    for src, dst, kind, _, line in analysis.code.edges(min_confidence=min_confidence):
        if kind is not EdgeKind.IMPORT and src != dst:
            nexts.setdefault(src, []).append((dst, kind, line))
    report: list[dict[str, Any]] = []
    for start in starts:
        # Breadth-first, so the first time a node is reached is along a shortest chain.
        came_from: dict[str, tuple[str, EdgeKind, int] | None] = {start.id: None}
        frontier = [start.id]
        while frontier:
            reached: list[str] = []
            for node in frontier:
                for dst, kind, line in sorted(nexts.get(node, ())):
                    if dst not in came_from:
                        came_from[dst] = (node, kind, line)
                        reached.append(dst)
            frontier = reached
        for goal in goals:
            steps: list[dict[str, Any]] | None = None
            if goal.id in came_from:
                steps = []
                node = goal.id
                while (link := came_from[node]) is not None:
                    steps.append(
                        {"from": link[0], "to": node, "kind": link[1].value, "line": link[2]}
                    )
                    node = link[0]
                steps.reverse()
            report.append({"from": start.id, "to": goal.id, "steps": steps})
    if json_output:
        typer.echo(json.dumps(report, indent=2))
    else:
        for item in report:
            if item["steps"] is None:
                typer.echo(f"{item['from']} does not reach {item['to']}")
                continue
            typer.echo(f"{item['from']} -> {item['to']}  ({len(item['steps'])} hops)")
            for step in item["steps"]:
                typer.echo(f"  {step['from']}  {step['kind']} at line {step['line']}  {step['to']}")
    if all(item["steps"] is None for item in report):
        raise typer.Exit(1)


@app.command()
def cycles(
    path: Annotated[Path, typer.Argument(help="Repository directory to analyse.")] = Path("."),
    min_confidence: Annotated[
        Confidence, typer.Option("--min-confidence", help="Weakest import to follow.")
    ] = Confidence.MEDIUM,
    check: Annotated[
        bool, typer.Option("--check", help="Exit 1 when an import cycle is found (for CI).")
    ] = False,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """List groups of files that import each other, directly or through other files.

    Each group is a strongly connected component of the file import graph; one concrete import
    loop through the group is shown so there is somewhere to start cutting.
    """
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
        use_git=False,
    )
    files: nx.DiGraph[str] = nx.DiGraph()
    for src, dst, _, _, _ in analysis.code.edges(EdgeKind.IMPORT, min_confidence):
        a, b = src.split("::", 1)[0], dst.split("::", 1)[0]
        if a != b:
            files.add_edge(a, b)
    groups: list[dict[str, Any]] = []
    for component in nx.strongly_connected_components(files):
        if len(component) < 2:
            continue
        members = sorted(component)
        loop = nx.find_cycle(files.subgraph(component), source=members[0])
        groups.append({"files": members, "loop": [edge[0] for edge in loop] + [loop[-1][1]]})
    groups.sort(key=lambda g: (-len(g["files"]), g["files"]))
    if json_output:
        typer.echo(json.dumps(groups, indent=2))
    elif not groups:
        typer.echo("No import cycles found.")
    else:
        for number, group in enumerate(groups, 1):
            typer.echo(f"cycle {number}: {len(group['files'])} files")
            for member in group["files"]:
                typer.echo(f"  {member}")
            typer.echo("  loop: " + " -> ".join(group["loop"]))
        typer.echo(f"{len(groups)} import cycles")
    if check and groups:
        raise typer.Exit(1)


def _render_site(
    path: Path,
    output: Path,
    *,
    depth: Depth,
    base: str | None,
    question: str | None,
    max_files: int,
    exclude: tuple[str, ...],
    include: tuple[str, ...],
    name: str | None,
    model: str | None,
    base_url: str | None,
    viewer: Path | None,
    no_cache: bool,
) -> None:
    """Analyse, narrate and write the site; bad input is a clean error and a non-zero exit."""
    started = time.perf_counter()
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        name=name,
        cache_dir=None if no_cache else path / ".codetour" / "cache",
    )
    client = OpenAICompatClient.from_env(model=model, base_url=base_url)
    tour, report = _tell(
        analysis, depth, client, question, base, None if no_cache else path / ".codetour" / "cache"
    )
    for problem in report.problems:
        typer.echo(f"warning: narration: {problem}", err=True)
    if report.model_disabled:
        typer.echo("warning: model unreachable; the rest of the tour uses templates", err=True)
    bundle, collected = make_bundle(tour, analysis.root)
    for skipped_path, reason in collected.skipped:
        typer.echo(f"warning: {skipped_path} not included in the site: {reason}", err=True)
    try:
        index = write_site(bundle, output, viewer)
    except ViewerNotBuiltError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from error
    codetour_file = write_codetour(tour, output / ".tours")
    elapsed = time.perf_counter() - started
    typer.echo(
        f"Parsed {tour.stats.files} files, {tour.stats.symbols} symbols in {elapsed:.1f}s\n"
        f"Tour: {tour.stats.stops} stops in {len(tour.chapters)} chapters → {index}\n"
        f"CodeTour file: {codetour_file}"
    )


@app.command()
def build(
    path: Annotated[Path, typer.Argument(help="Repository directory to tour.")] = Path("."),
    output: Annotated[Path, typer.Option("-o", "--output", help="Site directory to write.")] = Path(
        "tour"
    ),
    depth: Annotated[Depth, typer.Option(help="How long the tour should be.")] = Depth.STANDARD,
    base: Annotated[
        str | None,
        typer.Option(
            "--base",
            help="Tour what the working tree changes relative to this git revision (a diff tour).",
        ),
    ] = None,
    question: Annotated[
        str | None,
        typer.Option(
            "-q",
            "--question",
            help='Tour the code that answers a question, e.g. "how does checkout work?".',
        ),
    ] = None,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    name: NameOption = None,
    model: Annotated[
        str | None,
        typer.Option(
            help="Model for narration (env CODETOUR_MODEL). Without one, templates are used."
        ),
    ] = None,
    base_url: Annotated[
        str | None, typer.Option(help="OpenAI-compatible endpoint (env CODETOUR_BASE_URL).")
    ] = None,
    viewer: Annotated[
        Path | None,
        typer.Option(help="Directory with the built viewer (env CODETOUR_VIEWER_DIST)."),
    ] = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
) -> None:
    """Analyse the repository and write a static, deployable tour site."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    _render_site(
        path,
        output,
        depth=depth,
        base=base,
        question=question,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        name=name,
        model=model,
        base_url=base_url,
        viewer=viewer,
        no_cache=no_cache,
    )


@app.command()
def watch(
    path: Annotated[Path, typer.Argument(help="Repository directory to tour.")] = Path("."),
    output: Annotated[Path, typer.Option("-o", "--output", help="Site directory to write.")] = Path(
        "tour"
    ),
    depth: Annotated[Depth, typer.Option(help="How long the tour should be.")] = Depth.STANDARD,
    base: Annotated[
        str | None,
        typer.Option("--base", help="Keep a diff tour against this git revision up to date."),
    ] = None,
    question: Annotated[
        str | None,
        typer.Option("-q", "--question", help="Keep the tour of a question up to date."),
    ] = None,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    name: NameOption = None,
    model: Annotated[
        str | None,
        typer.Option(
            help="Model for narration (env CODETOUR_MODEL). Without one, templates are used."
        ),
    ] = None,
    base_url: Annotated[
        str | None, typer.Option(help="OpenAI-compatible endpoint (env CODETOUR_BASE_URL).")
    ] = None,
    viewer: Annotated[
        Path | None,
        typer.Option(help="Directory with the built viewer (env CODETOUR_VIEWER_DIST)."),
    ] = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    interval: Annotated[
        float, typer.Option(min=0.05, help="Seconds between checks for changes.")
    ] = 1.0,
    serve_site: Annotated[
        bool, typer.Option("--serve/--no-serve", help="Also serve the site locally.")
    ] = True,
    host: Annotated[str, typer.Option(help="Interface to serve on.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(min=0, max=65535, help="Port (0 picks a free one).")] = 8000,
) -> None:
    """Build the tour, then rebuild it when source files change (reload the page to see it)."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)

    def render() -> None:
        _render_site(
            path,
            output,
            depth=depth,
            base=base,
            question=question,
            max_files=max_files,
            exclude=tuple(exclude or ()),
            include=tuple(include or ()),
            name=name,
            model=model,
            base_url=base_url,
            viewer=viewer,
            no_cache=no_cache,
        )

    render()  # a failure here (no viewer, bad question) is fatal: there is nothing to keep fresh
    server = None
    if serve_site:
        try:
            server = make_server(output, host, port)
        except OSError as error:
            typer.echo(
                f"error: cannot listen on {host}:{port}: {error.strerror or error}", err=True
            )
            raise typer.Exit(2) from error
        threading.Thread(target=server.serve_forever, daemon=True).start()
        typer.echo(f"Serving {output} at http://{host}:{server.server_port}/")
    typer.echo(f"Watching {path} for changes (Ctrl+C to stop)")

    def on_change(changes: Changes) -> None:
        typer.echo(f"Changed: {changes.summary()}; rebuilding")
        try:
            render()
        except typer.Exit:
            pass  # the error is already printed; keep watching, the next edit may fix it
        except Exception as error:
            typer.echo(f"error: rebuild failed: {error}", err=True)

    try:
        watch_changes(
            lambda: snapshot(
                path,
                max_files=max_files,
                exclude=output,
                ignore=tuple(exclude or ()),
                include=tuple(include or ()),
            ),
            on_change,
            interval=interval,
        )
    except KeyboardInterrupt:
        typer.echo("Stopped.")
    finally:
        if server is not None:
            server.shutdown()
            server.server_close()


@app.command()
def quality(
    path: Annotated[Path, typer.Argument(help="Repository directory to measure.")] = Path("."),
    depth: Annotated[Depth, typer.Option(help="Tour depth to measure.")] = Depth.STANDARD,
    top: Annotated[
        int, typer.Option(min=1, help="Top-ranked symbols and files that count as essential.")
    ] = DEFAULT_TOP,
    min_coverage: Annotated[
        float | None,
        typer.Option(
            min=0, max=1, help="Exit 1 when the importance coverage is below this (0 to 1)."
        ),
    ] = None,
    min_entry_coverage: Annotated[
        float | None,
        typer.Option(
            min=0,
            max=1,
            help="Exit 1 when the share of toured entry points is below this (0 to 1).",
        ),
    ] = None,
    min_balance: Annotated[
        float | None,
        typer.Option(min=0, max=1, help="Exit 1 when the chapter balance is below this (0 to 1)."),
    ] = None,
    min_file_coverage: Annotated[
        float | None,
        typer.Option(
            min=0,
            max=1,
            help="Exit 1 when the share of top-ranked files toured is below this (0 to 1).",
        ),
    ] = None,
    baseline: Annotated[
        Path | None,
        typer.Option(
            help="Exit 1 when a metric fell against this earlier `quality --json` output.",
        ),
    ] = None,
    tolerance: Annotated[
        float,
        typer.Option(min=0, max=1, help="How far a metric may fall below --baseline (0 to 1)."),
    ] = DEFAULT_TOLERANCE,
    narrate: Annotated[
        bool,
        typer.Option(
            "--narrate", help="Also narrate with the model, to measure how much it wrote."
        ),
    ] = False,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    model: Annotated[
        str | None, typer.Option(help="Model for --narrate (env CODETOUR_MODEL).")
    ] = None,
    base_url: Annotated[
        str | None, typer.Option(help="OpenAI-compatible endpoint (env CODETOUR_BASE_URL).")
    ] = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
    summary: Annotated[
        Path | None,
        typer.Option(
            "--summary",
            help="Append a Markdown report to this file (e.g. $GITHUB_STEP_SUMMARY).",
        ),
    ] = None,
    junit: Annotated[
        Path | None,
        typer.Option(
            "--junit", help="Write a JUnit XML report (a failed case when the gate fails)."
        ),
    ] = None,
    github: Annotated[
        bool,
        typer.Option(
            "--github",
            help="Print each unmet gate as a GitHub Actions error annotation.",
        ),
    ] = False,
    sarif: Annotated[
        Path | None,
        typer.Option(
            "--sarif", help="Write a SARIF 2.1.0 log of the unmet gates for code scanning."
        ),
    ] = None,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """Score how well the overview tour covers the top-ranked code of the repository."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    if json_output and github:
        typer.echo("error: --json and --github cannot be combined", err=True)
        raise typer.Exit(2)
    previous: TourQuality | None = None
    if baseline is not None:
        try:
            previous = TourQuality.model_validate_json(baseline.read_text(encoding="utf-8"))
        except OSError as error:
            typer.echo(f"error: cannot read {baseline}: {error.strerror or error}", err=True)
            raise typer.Exit(2) from error
        except ValueError as error:
            typer.echo(f"error: {baseline} is not a `codetour quality --json` report", err=True)
            raise typer.Exit(2) from error
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        cache_dir=None if no_cache else path / ".codetour" / "cache",
    )
    if narrate:
        client = OpenAICompatClient.from_env(model=model, base_url=base_url)
        tour, _ = _tell(
            analysis, depth, client, None, None, None if no_cache else path / ".codetour" / "cache"
        )
    else:
        tour = build_tour(analysis, depth)
    result = measure_tour(tour, analysis.ranking, analysis.entries, top=top)
    if json_output:
        typer.echo(result.model_dump_json(indent=2))
    else:
        for line in format_quality(tour.repo, depth.value, result):
            typer.echo(line)
    if summary is not None:
        try:
            summary.parent.mkdir(parents=True, exist_ok=True)
            with summary.open("a", encoding="utf-8") as handle:
                handle.write(
                    quality_markdown(
                        tour.repo,
                        depth.value,
                        result,
                        min_coverage,
                        min_entry_coverage,
                        min_balance,
                        previous,
                        tolerance,
                        min_file_coverage=min_file_coverage,
                    )
                )
        except OSError as error:
            typer.echo(f"error: cannot write {summary}: {error.strerror or error}", err=True)
            raise typer.Exit(2) from error
    if junit is not None:
        try:
            junit.parent.mkdir(parents=True, exist_ok=True)
            junit.write_text(
                quality_junit(
                    tour.repo,
                    depth.value,
                    result,
                    min_coverage,
                    min_entry_coverage,
                    min_balance,
                    previous,
                    tolerance,
                    min_file_coverage=min_file_coverage,
                ),
                encoding="utf-8",
            )
        except OSError as error:
            typer.echo(f"error: cannot write {junit}: {error.strerror or error}", err=True)
            raise typer.Exit(2) from error
    if sarif is not None:
        try:
            sarif.parent.mkdir(parents=True, exist_ok=True)
            sarif.write_text(
                json.dumps(
                    quality_sarif(
                        tour.repo,
                        result,
                        min_coverage,
                        min_entry_coverage,
                        min_balance,
                        previous,
                        tolerance,
                        min_file_coverage=min_file_coverage,
                    ),
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
        except OSError as error:
            typer.echo(f"error: cannot write {sarif}: {error.strerror or error}", err=True)
            raise typer.Exit(2) from error
    failures = gate_failures(
        result,
        min_coverage,
        min_entry_coverage,
        min_balance,
        previous,
        tolerance,
        min_file_coverage=min_file_coverage,
    )
    for kind, message in failures:
        if github:
            typer.echo(quality_annotation(kind, message))
        else:
            typer.echo(f"error: {message}", err=True)
    if failures:
        raise typer.Exit(1)


@app.command(name="json")
def json_command(
    path: Annotated[Path, typer.Argument(help="Repository directory to tour.")] = Path("."),
    output: Annotated[
        Path | None, typer.Option("-o", "--output", help="Write tour.json here (default: stdout).")
    ] = None,
    depth: Annotated[Depth, typer.Option(help="How long the tour should be.")] = Depth.STANDARD,
    base: Annotated[
        str | None,
        typer.Option(
            "--base",
            help="Tour what the working tree changes relative to this git revision (a diff tour).",
        ),
    ] = None,
    question: Annotated[
        str | None,
        typer.Option(
            "-q",
            "--question",
            help='Tour the code that answers a question, e.g. "how does checkout work?".',
        ),
    ] = None,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    name: NameOption = None,
    model: Annotated[
        str | None,
        typer.Option(
            help="Model for narration (env CODETOUR_MODEL). Without one, templates are used."
        ),
    ] = None,
    base_url: Annotated[
        str | None, typer.Option(help="OpenAI-compatible endpoint (env CODETOUR_BASE_URL).")
    ] = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
) -> None:
    """Analyse the repository and print the tour as JSON."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        name=name,
        cache_dir=None if no_cache else path / ".codetour" / "cache",
    )
    client = OpenAICompatClient.from_env(model=model, base_url=base_url)
    tour, report = _tell(
        analysis, depth, client, question, base, None if no_cache else path / ".codetour" / "cache"
    )
    for problem in report.problems:
        typer.echo(f"warning: narration: {problem}", err=True)
    if report.model_disabled:
        typer.echo("warning: model unreachable; the rest of the tour uses templates", err=True)
    for number, names in sorted(report.flagged.items()):
        typer.echo(
            f"warning: stop {number}: removed unknown identifiers {', '.join(names)}", err=True
        )
    text = tour.model_dump_json(indent=2) + "\n"
    if output is None:
        typer.echo(text, nl=False)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
        typer.echo(f"Tour: {tour.stats.stops} stops in {len(tour.chapters)} chapters → {output}")


@app.command(name="export")
def export_command(
    path: Annotated[Path, typer.Argument(help="Repository directory to tour.")] = Path("."),
    output: Annotated[
        Path | None,
        typer.Option(
            "-o", "--output", help="Directory for overview.tour (default: <path>/.tours)."
        ),
    ] = None,
    depth: Annotated[Depth, typer.Option(help="How long the tour should be.")] = Depth.STANDARD,
    base: Annotated[
        str | None,
        typer.Option(
            "--base",
            help="Tour what the working tree changes relative to this git revision (a diff tour).",
        ),
    ] = None,
    question: Annotated[
        str | None,
        typer.Option(
            "-q",
            "--question",
            help='Tour the code that answers a question, e.g. "how does checkout work?".',
        ),
    ] = None,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    name: NameOption = None,
    model: Annotated[
        str | None,
        typer.Option(
            help="Model for narration (env CODETOUR_MODEL). Without one, templates are used."
        ),
    ] = None,
    base_url: Annotated[
        str | None, typer.Option(help="OpenAI-compatible endpoint (env CODETOUR_BASE_URL).")
    ] = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
) -> None:
    """Write a CodeTour .tour file that plays in VS Code with the CodeTour extension."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        name=name,
        cache_dir=None if no_cache else path / ".codetour" / "cache",
    )
    client = OpenAICompatClient.from_env(model=model, base_url=base_url)
    tour, report = _tell(
        analysis, depth, client, question, base, None if no_cache else path / ".codetour" / "cache"
    )
    for problem in report.problems:
        typer.echo(f"warning: narration: {problem}", err=True)
    if report.model_disabled:
        typer.echo("warning: model unreachable; the rest of the tour uses templates", err=True)
    target = write_codetour(tour, output or path / ".tours")
    typer.echo(f"Tour: {tour.stats.stops} stops in {len(tour.chapters)} chapters → {target}")


@app.command()
def markdown(
    path: Annotated[Path, typer.Argument(help="Repository directory to tour.")] = Path("."),
    output: Annotated[
        Path | None,
        typer.Option("-o", "--output", help="Markdown file to write (default: stdout)."),
    ] = None,
    depth: Annotated[Depth, typer.Option(help="How long the tour should be.")] = Depth.STANDARD,
    base: Annotated[
        str | None,
        typer.Option(
            "--base",
            help="Tour what the working tree changes relative to this git revision (a diff tour).",
        ),
    ] = None,
    question: Annotated[
        str | None,
        typer.Option(
            "-q",
            "--question",
            help='Tour the code that answers a question, e.g. "how does checkout work?".',
        ),
    ] = None,
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    exclude: ExcludeOption = None,
    include: IncludeOption = None,
    name: NameOption = None,
    model: Annotated[
        str | None,
        typer.Option(
            help="Model for narration (env CODETOUR_MODEL). Without one, templates are used."
        ),
    ] = None,
    base_url: Annotated[
        str | None, typer.Option(help="OpenAI-compatible endpoint (env CODETOUR_BASE_URL).")
    ] = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Do not read or write the parse cache.")
    ] = False,
) -> None:
    """Write the tour as a single Markdown document with code excerpts."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    analysis = analyse(
        path,
        max_files=max_files,
        exclude=tuple(exclude or ()),
        include=tuple(include or ()),
        name=name,
        cache_dir=None if no_cache else path / ".codetour" / "cache",
    )
    client = OpenAICompatClient.from_env(model=model, base_url=base_url)
    tour, report = _tell(
        analysis, depth, client, question, base, None if no_cache else path / ".codetour" / "cache"
    )
    for problem in report.problems:
        typer.echo(f"warning: narration: {problem}", err=True)
    if report.model_disabled:
        typer.echo("warning: model unreachable; the rest of the tour uses templates", err=True)
    if output is None:
        typer.echo(tour_to_markdown(tour, analysis.root), nl=False)
    else:
        target = write_markdown(tour, analysis.root, output)
        typer.echo(f"Tour: {tour.stats.stops} stops in {len(tour.chapters)} chapters → {target}")


@app.command()
def verify(
    path: Annotated[
        Path,
        typer.Argument(help="Repository directory (checks <path>/.tours) or a single .tour file."),
    ] = Path("."),
    root: Annotated[
        Path | None,
        typer.Option(help="Repository root the steps are relative to (default: the directory)."),
    ] = None,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
    github: Annotated[
        bool,
        typer.Option(
            "--github",
            help="Print problems as GitHub Actions error annotations on the .tour files.",
        ),
    ] = False,
    sarif: Annotated[
        Path | None,
        typer.Option(
            "--sarif",
            help="Write the problems as a SARIF 2.1.0 file for GitHub code scanning.",
        ),
    ] = None,
    junit: Annotated[
        Path | None,
        typer.Option(
            "--junit",
            help="Write a JUnit XML report (one test case per .tour file) for CI test views.",
        ),
    ] = None,
    summary: Annotated[
        Path | None,
        typer.Option(
            "--summary",
            help="Append a Markdown report to this file (e.g. $GITHUB_STEP_SUMMARY).",
        ),
    ] = None,
    fix: Annotated[
        bool,
        typer.Option(
            "--fix",
            help="Rewrite steps whose symbol moved within its file (only unambiguous moves).",
        ),
    ] = False,
) -> None:
    """Check committed .tour files against the code: moved or deleted files and symbols exit 1."""
    if json_output and github:
        typer.echo("error: --json and --github cannot be combined", err=True)
        raise typer.Exit(2)
    if path.is_file():
        repo = root or (path.parent.parent if path.parent.name == ".tours" else path.parent)
        tour_files = [path]
    elif path.is_dir():
        repo = root or path
        tours_dir = path / ".tours"
        tour_files = find_tour_files(tours_dir if tours_dir.is_dir() else path)
    else:
        typer.echo(f"error: {path} does not exist", err=True)
        raise typer.Exit(2)
    if not repo.is_dir():
        typer.echo(f"error: {repo} is not a directory", err=True)
        raise typer.Exit(2)
    if not tour_files:
        typer.echo(f"error: no .tour files found under {path}", err=True)
        raise typer.Exit(2)
    relocated = sum(relocate_tour_file(f, repo) for f in tour_files) if fix else 0
    result = verify_tours(tour_files, repo)
    if relocated and not json_output:
        typer.echo(f"Moved {relocated} steps to where their code now is.")
    if json_output:
        typer.echo(
            json.dumps(
                {
                    "tours": result.tours,
                    "steps": result.steps,
                    "moved": relocated,
                    "problems": [
                        {"tour": p.tour, "step": p.step, "message": p.message}
                        for p in result.problems
                    ],
                },
                indent=2,
            )
        )
    else:
        for found in result.problems:
            typer.echo(github_annotation(found, repo) if github else str(found))
        typer.echo(
            f"Checked {result.steps} steps in {result.tours} tours: "
            + (f"{len(result.problems)} problems" if result.problems else "all steps are current")
        )
    if sarif is not None:
        try:
            sarif.write_text(
                json.dumps(sarif_report(result.problems, repo), indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as error:
            typer.echo(f"error: cannot write {sarif}: {error.strerror or error}", err=True)
            raise typer.Exit(2) from error
    if junit is not None:
        try:
            junit.write_text(junit_report(tour_files, result, repo), encoding="utf-8")
        except OSError as error:
            typer.echo(f"error: cannot write {junit}: {error.strerror or error}", err=True)
            raise typer.Exit(2) from error
    if summary is not None:
        try:
            with summary.open("a", encoding="utf-8") as handle:
                handle.write(summary_markdown(result, repo))
        except OSError as error:
            typer.echo(f"error: cannot write {summary}: {error.strerror or error}", err=True)
            raise typer.Exit(2) from error
    if result.problems:
        raise typer.Exit(1)


@app.command()
def serve(
    directory: Annotated[
        Path, typer.Argument(help="Site directory written by `codetour build`.")
    ] = Path("tour"),
    host: Annotated[str, typer.Option(help="Interface to listen on.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(min=0, max=65535, help="Port (0 picks a free one).")] = 8000,
) -> None:
    """Serve a built tour site locally."""
    try:
        server = make_server(directory, host, port)
    except SiteNotFoundError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from error
    except OSError as error:
        typer.echo(f"error: cannot listen on {host}:{port}: {error.strerror or error}", err=True)
        raise typer.Exit(2) from error
    typer.echo(f"Serving {directory} at http://{host}:{server.server_port}/ (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        typer.echo("Stopped.")
    finally:
        server.server_close()


def main() -> None:
    app()
