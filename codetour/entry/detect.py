"""Run every detector over a repository's parsed files."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from codetour.entry.context import FileView, RepoFacts
from codetour.entry.detectors import DETECTORS, Detector
from codetour.entry.models import EntryKind, EntryPoint
from codetour.parse.models import FileParse

_KIND_ORDER = {k: i for i, k in enumerate(EntryKind)}


def detect_entry_points(
    parses: Iterable[FileParse],
    read: Callable[[str], str],
    manifests: Mapping[str, str] | None = None,
    detectors: Iterable[Detector] = DETECTORS,
) -> list[EntryPoint]:
    """Detect entry points. ``read`` returns a file's text by its repo-relative path."""
    parse_list = list(parses)
    facts = RepoFacts(frozenset(p.path for p in parse_list), dict(manifests or {}))
    detector_list = list(detectors)
    found: dict[tuple[str, int, str, str], EntryPoint] = {}
    for parse in parse_list:
        view = FileView(parse.path, parse, read(parse.path), facts)
        for detector in detector_list:
            for entry in detector.run(view):
                found.setdefault((entry.path, entry.line, entry.framework, entry.label), entry)
    return sorted(found.values(), key=lambda e: (_KIND_ORDER[e.kind], e.path, e.line, e.label))
