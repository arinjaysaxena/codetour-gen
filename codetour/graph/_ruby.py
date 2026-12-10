"""Import resolution for Ruby: ``require_relative`` and load-path ``require``.

``require_relative`` is resolved against the importing file's directory. A plain ``require``
searches the conventional load paths (``lib``, ``app``, the repository root); anything that
matches no file of the repository is a gem or standard library. A match found only by a path
suffix is never ``high`` confidence.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.parse.models import FileParse, Reference

_EXT = ".rb"
_LOAD_PATHS = ("lib", "app", "")


def _with_ext(path: str) -> str:
    return path if path.endswith(_EXT) else path + _EXT


def resolve_ruby(importer: FileParse, ref: Reference, index: RepoIndex) -> ResolvedImport:
    me = importer.path
    spec = (ref.module or ref.name).strip()
    if ref.receiver == "require_relative":
        target = posixpath.normpath(posixpath.join(posixpath.dirname(me), _with_ext(spec)))
        if target in index.files:
            return resolved(me, ref, (target,), module=True)
        return unresolved(me, ref, f"no Ruby file {target!r} for require_relative {spec!r}")
    if spec.startswith(("./", "../")):  # ``require "./x"`` is relative to the working directory
        target = posixpath.normpath(_with_ext(spec))
        if target in index.files:
            return resolved(me, ref, (target,), confidence=Confidence.MEDIUM, module=True)
        return unresolved(me, ref, f"no Ruby file {target!r} for require {spec!r}")
    wanted = _with_ext(spec.lstrip("/"))
    for root in _LOAD_PATHS:
        candidate = posixpath.join(root, wanted) if root else wanted
        if candidate in index.files:
            return resolved(me, ref, (candidate,), module=True)
    nested = sorted(p for p in index.files if p.endswith("/lib/" + wanted))
    if nested:  # a gem vendored in a subdirectory of a monorepo
        return resolved(me, ref, (nested[0],), confidence=Confidence.MEDIUM, module=True)
    return external(me, ref)
