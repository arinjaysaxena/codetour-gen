"""Import resolution for C and C++: ``#include`` directives.

A quoted include is searched next to the including file, then from the repository root and the
conventional include directories. An include that matches no file of the repository is a system
or third-party header. A path matched only by its suffix is never ``high`` confidence, and a
suffix that fits several files is reported as unresolved instead of guessed.

Including a header brings its declarations into scope, but the code lives in the implementation
file that shares its name (``order.h`` and ``order.cpp``), so those files are bound as well.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.parse.models import FileParse, Reference

_HEADER_EXT = frozenset({".h", ".hh", ".hpp", ".hxx"})
_IMPL_EXT = frozenset({".c", ".cc", ".cpp", ".cxx"})
_INCLUDE_ROOTS = ("", "include", "inc", "src", "lib")


def _implementations(index: RepoIndex, header: str) -> list[str]:
    stem, ext = posixpath.splitext(header)
    if ext not in _HEADER_EXT:
        return []
    candidates = [
        p
        for p in index.with_stem(posixpath.basename(stem))
        if posixpath.splitext(p)[1] in _IMPL_EXT and p != header
    ]
    beside = [p for p in candidates if posixpath.dirname(p) == posixpath.dirname(header)]
    if beside:
        return beside
    return candidates if len(candidates) == 1 else []


def _bind(
    me: str, ref: Reference, index: RepoIndex, header: str, confidence: Confidence
) -> ResolvedImport:
    targets = (header, *_implementations(index, header))
    return resolved(me, ref, targets, confidence=confidence, note=f"include {header}")


def resolve_cpp(importer: FileParse, ref: Reference, index: RepoIndex) -> ResolvedImport:
    me = importer.path
    raw = (ref.module or ref.name).strip()
    system = raw.startswith("<")
    spec = raw.strip("<>").strip()
    if not spec:
        return external(me, ref)

    if not system:
        beside = posixpath.normpath(posixpath.join(posixpath.dirname(me), spec))
        if beside in index.files and beside != me:
            return _bind(me, ref, index, beside, Confidence.HIGH)
    for root in _INCLUDE_ROOTS:
        candidate = posixpath.normpath(posixpath.join(root, spec)) if root else spec
        if candidate in index.files and candidate != me:
            return _bind(me, ref, index, candidate, Confidence.HIGH)

    if spec.startswith(("./", "../")) or spec.startswith("/"):
        return unresolved(me, ref, f"no file {spec!r} for include {raw}")
    wanted = "/" + spec.lstrip("/")
    nested = sorted(p for p in index.files if p.endswith(wanted) and p != me)
    if len(nested) == 1:
        return _bind(me, ref, index, nested[0], Confidence.MEDIUM)
    if nested:
        return unresolved(me, ref, f"include {raw} matches {len(nested)} files: ambiguous")
    return external(me, ref)
