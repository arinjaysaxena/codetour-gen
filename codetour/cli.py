"""Command line interface."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Annotated

import typer

from codetour import __version__
from codetour.parse import parse_repo
from codetour.scan import ScanLimits, SkipReason, scan_repo

app = typer.Typer(
    help="Guided tours of a code repository, built from static analysis.",
    no_args_is_help=True,
    add_completion=False,
)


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


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="Repository directory to scan.")] = Path("."),
    max_files: Annotated[int, typer.Option(min=1, help="Stop after this many files.")] = 5000,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print machine-readable output.")
    ] = False,
) -> None:
    """List the supported source files the engine would analyse."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    result = scan_repo(path, ScanLimits(max_files=max_files))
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
) -> None:
    """Parse the repository and report how many symbols and references were found."""
    if not path.is_dir():
        typer.echo(f"error: {path} is not a directory", err=True)
        raise typer.Exit(2)
    scanned = scan_repo(path, ScanLimits(max_files=max_files))
    cache = None if no_cache else (cache_dir or path / ".codetour" / "cache")
    started = time.perf_counter()
    outcome = parse_repo(path, scanned.files, cache_dir=cache, workers=workers)
    elapsed = time.perf_counter() - started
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


def main() -> None:
    app()
