"""Entry-point detection: where execution or a request enters the code base."""

from codetour.entry.context import FileView, RepoFacts
from codetour.entry.detect import detect_entry_points
from codetour.entry.detectors import DETECTORS, Detector
from codetour.entry.models import EntryKind, EntryPoint

__all__ = [
    "DETECTORS",
    "Detector",
    "EntryKind",
    "EntryPoint",
    "FileView",
    "RepoFacts",
    "detect_entry_points",
]
