"""The data the viewer needs: the tour plus the source text of every file it shows."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from codetour.plan import Tour

DEFAULT_MAX_FILE_BYTES = 400_000


class TourBundle(BaseModel):
    """Everything embedded in the page: ``tour`` is the versioned ``tour.json`` content."""

    model_config = ConfigDict(frozen=True)

    tour: Tour
    sources: dict[str, str]


@dataclass
class SourceCollection:
    sources: dict[str, str] = field(default_factory=dict)
    #: ``(path, reason)`` for files that could not be included; the viewer shows a notice for them.
    skipped: list[tuple[str, str]] = field(default_factory=list)


def _inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.relative_to(root)
    except ValueError:
        return False
    return True


def collect_sources(
    tour: Tour, root: Path, *, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES
) -> SourceCollection:
    """Read each file a stop points into, once, refusing anything outside ``root``.

    Paths come from our own analysis, but a symlink in the repository could still lead out of it, so
    every path is resolved and checked before it is read.
    """
    base = root.resolve()
    result = SourceCollection()
    for path in dict.fromkeys(stop.path for stop in tour.stops):
        resolved = (base / path).resolve()
        if not _inside(base, resolved):
            result.skipped.append((path, "outside the repository"))
            continue
        try:
            if not resolved.is_file():
                result.skipped.append((path, "not a file"))
                continue
            if resolved.stat().st_size > max_file_bytes:
                result.skipped.append((path, f"larger than {max_file_bytes} bytes"))
                continue
            raw = resolved.read_bytes()
        except OSError as error:
            result.skipped.append((path, error.strerror or str(error)))
            continue
        result.sources[path] = raw.decode("utf-8", errors="replace")
    return result


def make_bundle(
    tour: Tour, root: Path, *, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES
) -> tuple[TourBundle, SourceCollection]:
    collected = collect_sources(tour, root, max_file_bytes=max_file_bytes)
    return TourBundle(tour=tour, sources=collected.sources), collected
