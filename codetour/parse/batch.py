"""Parse many files in parallel with a process pool, through the content-hash cache.

Parsing is CPU bound and tree-sitter releases nothing the GIL cares about, so threads would not
help: files are fanned out to worker processes instead. Results always come back in the order of
the input list, so downstream stages (graph, ranking, golden tours) are deterministic no matter
how the work was scheduled. A file that cannot be read or parsed is reported, never fatal.
"""

from __future__ import annotations

import multiprocessing
import os
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, field
from pathlib import Path

from codetour.parse.core import CACHE_NAMESPACE, parse_cached, parse_file
from codetour.parse.models import FileParse
from codetour.scan.cache import ParseCache
from codetour.scan.walker import SourceFile

# Starting workers costs far more than parsing a handful of files.
SERIAL_THRESHOLD = 24
_CHUNK_TARGET = 16


@dataclass(frozen=True)
class ParseFailure:
    path: str
    message: str


@dataclass
class ParseOutcome:
    parses: list[FileParse] = field(default_factory=list)
    failures: list[ParseFailure] = field(default_factory=list)
    cache_hits: int = 0
    cache_misses: int = 0

    @property
    def symbol_count(self) -> int:
        return sum(len(p.symbols) for p in self.parses)

    @property
    def reference_count(self) -> int:
        return sum(len(p.references) for p in self.parses)


@dataclass(frozen=True)
class _Job:
    root: str
    file: SourceFile
    cache_dir: str | None


@dataclass(frozen=True)
class _Result:
    path: str
    parse: FileParse | None
    error: str | None
    cache_hit: bool


def _run(job: _Job) -> _Result:
    """Worker entry point. Must be importable at module level so it can be pickled."""
    path = Path(job.root) / job.file.path
    try:
        data = path.read_bytes()
    except OSError as exc:
        return _Result(job.file.path, None, f"cannot read file: {exc.strerror or exc}", False)
    try:
        if job.cache_dir is None:
            return _Result(
                job.file.path, parse_file(job.file.path, data, job.file.language), None, False
            )
        cache = ParseCache(job.cache_dir, CACHE_NAMESPACE)
        parsed = parse_cached(cache, job.file.path, data, job.file.language)
        return _Result(job.file.path, parsed, None, cache.hits > 0)
    except Exception as exc:  # a parser bug on one file must not sink the whole run
        return _Result(job.file.path, None, f"{type(exc).__name__}: {exc}", False)


def default_workers() -> int:
    return max(1, min(os.cpu_count() or 1, 8))


def parse_repo(
    root: str | Path,
    files: Sequence[SourceFile],
    *,
    cache_dir: str | Path | None = None,
    workers: int | None = None,
) -> ParseOutcome:
    """Parse ``files`` (paths relative to ``root``); ``workers=1`` forces in-process parsing."""
    jobs = [_Job(str(root), f, str(cache_dir) if cache_dir is not None else None) for f in files]
    worker_count = default_workers() if workers is None else max(1, workers)
    results = _execute(jobs, worker_count)

    outcome = ParseOutcome()
    for result in results:
        if result.parse is not None:
            outcome.parses.append(result.parse)
            if cache_dir is not None:
                if result.cache_hit:
                    outcome.cache_hits += 1
                else:
                    outcome.cache_misses += 1
        else:
            outcome.failures.append(ParseFailure(result.path, result.error or "unknown error"))
    return outcome


def _execute(jobs: list[_Job], workers: int) -> list[_Result]:
    if workers == 1 or len(jobs) < SERIAL_THRESHOLD:
        return [_run(job) for job in jobs]
    chunk = max(1, min(_CHUNK_TARGET, len(jobs) // (workers * 4) or 1))
    context = multiprocessing.get_context("spawn")
    try:
        with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
            return list(pool.map(_run, jobs, chunksize=chunk))
    except BrokenProcessPool:
        # A worker died (for example the OS killed it for memory). Redo the work in-process
        # rather than lose the run; cached entries make this cheap.
        return [_run(job) for job in jobs]
