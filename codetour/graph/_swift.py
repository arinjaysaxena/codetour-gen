"""Import resolution for Swift: a module is a SwiftPM target (``Sources/<Module>/``).

Swift imports whole modules, never files, so every import is a wildcard over the files of the
target. Without a Swift package manifest layout, a directory named after the module is the
fallback, and that match is ``medium`` confidence. Imports that match nothing in the repository
(Foundation, SwiftUI, Vapor, ...) are external. Names inside the importing module need no
import at all and are bound by the symbol table's unique-name rule.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved
from codetour.graph.repo_index import RepoIndex
from codetour.parse.models import FileParse, Reference

_EXT = ".swift"


def _module_files(index: RepoIndex, module: str) -> tuple[list[str], bool]:
    """Files of ``module`` and whether they sit in the SwiftPM ``Sources/<module>`` layout."""
    swiftpm: list[str] = []
    loose: list[str] = []
    for path in sorted(index.files):
        if not path.endswith(_EXT):
            continue
        parts = posixpath.dirname(path).split("/")
        for i, part in enumerate(parts):
            if part != module:
                continue
            if i > 0 and parts[i - 1] == "Sources":
                swiftpm.append(path)
            elif i == 0 or parts[i - 1] != "Tests":
                loose.append(path)
            break
    if swiftpm:
        return swiftpm, True
    return loose, False


def resolve_swift(importer: FileParse, ref: Reference, index: RepoIndex) -> ResolvedImport:
    module = (ref.module or ref.name).split(".")[0]
    files, swiftpm = _module_files(index, module)
    own = importer.path
    files = [p for p in files if p != own]
    if not files:
        return external(own, ref)
    return resolved(
        own,
        ref,
        tuple(files),
        confidence=Confidence.HIGH if swiftpm else Confidence.MEDIUM,
        note=f"module {module}",
    )
