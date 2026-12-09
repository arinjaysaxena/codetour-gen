"""Opt-in benchmark on real open-source repositories (``make bench``).

Each repository is cloned at a fixed commit into ``bench/.cache`` and analysed twice with a cold
parse cache, then once more with a warm one. The report lists parse time, graph size and tour
stability (the two cold runs must produce byte-identical tours).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from codetour.pipeline import analyse, build_tour

CACHE_ROOT = Path(__file__).resolve().parent / ".cache"


@dataclass(frozen=True)
class Target:
    name: str
    url: str
    commit: str
    language: str


TARGETS: tuple[Target, ...] = (
    Target(
        "click",
        "https://github.com/pallets/click",
        "874ca2bc1c30d93a4ac6e36a15ed685eafe89097",
        "python",
    ),
    Target(
        "express",
        "https://github.com/expressjs/express",
        "04bc62787be974874bc1467b23606c36bc9779ba",
        "javascript",
    ),
    Target(
        "cobra", "https://github.com/spf13/cobra", "a0a6ae020bb3899ff0276067863e50523f897370", "go"
    ),
    Target(
        "axum",
        "https://github.com/tokio-rs/axum",
        "ef8a9e812c1b49b61d21813cb30f5982d8da56df",
        "rust",
    ),
    Target(
        "spring-petclinic",
        "https://github.com/spring-projects/spring-petclinic",
        "1a87d2987d2cb7bd4247859db286b068cad1c40c",
        "java",
    ),
)


@dataclass(frozen=True)
class Result:
    name: str
    commit: str
    files: int
    symbols: int
    edges: int
    stops: int
    cold_seconds: float
    warm_seconds: float
    stable: bool


def _git(args: list[str], cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def checkout(target: Target, cache_root: Path = CACHE_ROOT) -> Path:
    """Clone ``target`` and check out exactly its pinned commit (re-used when already there)."""
    dest = cache_root / target.name
    if dest.is_dir():
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=dest, capture_output=True, text=True, check=False
        ).stdout.strip()
        if head == target.commit:
            return dest
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    _git(["init", "-q"], dest)
    _git(["remote", "add", "origin", target.url], dest)
    _git(["fetch", "-q", "--depth", "1", "origin", target.commit], dest)
    _git(["checkout", "-q", "FETCH_HEAD"], dest)
    return dest


def measure(target: Target, repo: Path) -> Result:
    """Analyse ``repo`` cold twice (comparing the tours) and once warm."""
    cache = repo / ".codetour" / "cache"

    def run(*, cold: bool) -> tuple[float, str, int, int, int, int]:
        if cold:
            shutil.rmtree(cache, ignore_errors=True)
        started = time.perf_counter()
        analysis = analyse(repo, cache_dir=cache, use_git=False)
        tour = build_tour(analysis)
        elapsed = time.perf_counter() - started
        return (
            elapsed,
            tour.model_dump_json(),
            len(analysis.scan.files),
            analysis.parsed.symbol_count,
            analysis.code.graph.number_of_edges(),
            len(tour.stops),
        )

    cold, first, files, symbols, edges, stops = run(cold=True)
    _, second, *_ = run(cold=True)
    warm, *_ = run(cold=False)
    return Result(
        target.name, target.commit, files, symbols, edges, stops, cold, warm, first == second
    )


def render(results: list[Result]) -> str:
    head = (
        f"{'repo':<18}{'files':>7}{'symbols':>9}{'edges':>9}{'stops':>7}"
        f"{'cold s':>8}{'warm s':>8}  stable"
    )
    rows = [
        f"{r.name:<18}{r.files:>7}{r.symbols:>9}{r.edges:>9}{r.stops:>7}"
        f"{r.cold_seconds:>8.2f}{r.warm_seconds:>8.2f}  {'yes' if r.stable else 'NO'}"
        for r in results
    ]
    return "\n".join([head, *rows])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("only", nargs="*", help="Repository names to run (default: all).")
    parser.add_argument("--json", type=Path, help="Also write the results to this file.")
    args = parser.parse_args(argv)
    known = {t.name: t for t in TARGETS}
    unknown = [n for n in args.only if n not in known]
    if unknown:
        print(
            f"error: unknown repositories {unknown}; choose from {sorted(known)}", file=sys.stderr
        )
        return 2
    chosen = [known[n] for n in args.only] or list(TARGETS)
    results: list[Result] = []
    for target in chosen:
        print(f"-> {target.name} @ {target.commit[:10]}", file=sys.stderr)
        try:
            results.append(measure(target, checkout(target)))
        except subprocess.CalledProcessError as exc:
            print(f"error: {target.name}: {exc.stderr.strip() or exc}", file=sys.stderr)
            return 1
    print(render(results))
    if args.json:
        args.json.write_text(json.dumps([asdict(r) for r in results], indent=2) + "\n")
    return 0 if all(r.stable for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
