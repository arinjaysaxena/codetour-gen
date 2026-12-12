"""Detect source changes by polling file fingerprints, for ``codetour watch``.

Polling keeps the watcher dependency-free and behaves the same on every OS and file system.
Re-analysis stays cheap because the parse cache is keyed by content hash: only files whose
content changed are parsed again.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from codetour.scan import ScanLimits, scan_repo

Fingerprints = dict[str, tuple[int, int]]
"""Repo-relative POSIX path -> (mtime in ns, size in bytes)."""


@dataclass(frozen=True)
class Changes:
    added: tuple[str, ...] = ()
    modified: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.added or self.modified or self.removed)

    @property
    def count(self) -> int:
        return len(self.added) + len(self.modified) + len(self.removed)

    def summary(self) -> str:
        parts = [
            f"{len(paths)} {label}"
            for label, paths in (
                ("added", self.added),
                ("modified", self.modified),
                ("removed", self.removed),
            )
            if paths
        ]
        return ", ".join(parts) or "no changes"


def snapshot(
    root: Path,
    *,
    max_files: int = 5000,
    exclude: Path | None = None,
    ignore: tuple[str, ...] = (),
    include: tuple[str, ...] = (),
) -> Fingerprints:
    """Fingerprint every source file the engine would analyse.

    Files under ``exclude`` (the output directory, when it lives inside the repository) are
    left out so that writing the site never triggers another rebuild.
    """
    base = root.resolve()
    skip: str | None = None
    if exclude is not None:
        try:
            skip = exclude.resolve().relative_to(base).as_posix()
        except ValueError:
            skip = None
    prints: Fingerprints = {}
    for source in scan_repo(
        base, ScanLimits(max_files=max_files, exclude=ignore, include=include)
    ).files:
        if skip and (source.path == skip or source.path.startswith(skip + "/")):
            continue
        try:
            stat = (base / source.path).stat()
        except OSError:
            continue  # deleted between the scan and the stat
        prints[source.path] = (stat.st_mtime_ns, stat.st_size)
    return prints


def diff_snapshots(old: Fingerprints, new: Fingerprints) -> Changes:
    return Changes(
        added=tuple(sorted(set(new) - set(old))),
        modified=tuple(sorted(p for p in new.keys() & old.keys() if new[p] != old[p])),
        removed=tuple(sorted(set(old) - set(new))),
    )


def watch(
    take_snapshot: Callable[[], Fingerprints],
    on_change: Callable[[Changes], None],
    *,
    interval: float = 1.0,
    settle: float = 0.5,
    should_stop: Callable[[], bool] = lambda: False,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Poll until ``should_stop`` returns true, calling ``on_change`` once per burst of edits.

    After a change is seen the watcher waits until the snapshot stops changing for ``settle``
    seconds, so a save that touches many files (a branch switch, a formatter run) triggers one
    rebuild. The baseline is taken before ``on_change`` runs, so edits made during a rebuild
    are noticed on the next poll instead of being lost.
    """
    if interval <= 0 or settle < 0:
        raise ValueError("interval must be positive and settle must not be negative")
    baseline = take_snapshot()
    while not should_stop():
        sleep(interval)
        if should_stop():
            return
        current = take_snapshot()
        if current == baseline:
            continue
        while not should_stop():
            sleep(settle)
            later = take_snapshot()
            if later == current:
                break
            current = later
        changes = diff_snapshots(baseline, current)
        baseline = current
        if changes:
            on_change(changes)
