"""Import resolution for Julia: ``include("file.jl")`` and ``using``/``import`` of modules.

``include`` takes a path relative to the including file. A module name (``using .Models``,
``import ..Models: Order``, ``using Shop.Models``) binds its last component, and by Julia's
convention a module lives in a file of the same name (``Models.jl``, also found case-insensitively
for ``models.jl``). A module with no such file belongs to Base, the standard library or a
dependency and is external. A name taken with ``using M: a`` binds the declaration of that name
when the module's file declares it at the top level.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference


def _module_files(module: str, me: str, index: RepoIndex) -> list[str]:
    exact = [p for p in index.with_stem(module) if p.endswith(".jl") and p != me]
    if exact:
        return exact
    wanted = module.lower()
    return sorted(
        p
        for p in index.files
        if p.endswith(".jl")
        and p != me
        and posixpath.splitext(posixpath.basename(p))[0].lower() == wanted
    )


def _nearest(candidates: list[str], me: str) -> tuple[str, Confidence] | None:
    """The file in the importer's directory, else the only candidate (medium confidence)."""
    here = posixpath.dirname(me)
    beside = [p for p in candidates if posixpath.dirname(p) == here]
    if len(beside) == 1:
        return beside[0], Confidence.HIGH
    if len(candidates) == 1:
        return candidates[0], Confidence.MEDIUM
    return None


def resolve_julia(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    spec = (ref.module or ref.name).strip()
    if spec.endswith(".jl"):  # include("path.jl")
        target = posixpath.normpath(posixpath.join(posixpath.dirname(me), spec))
        if target not in index.files:
            return unresolved(me, ref, f"no Julia file {target!r} for include {spec!r}")
        return resolved(me, ref, (target,), module=True)
    candidates = _module_files(spec, me, index)
    if not candidates:
        return external(me, ref)
    found = _nearest(candidates, me)
    if found is None:
        return unresolved(me, ref, f"{len(candidates)} files could define module {spec!r}")
    target, confidence = found
    if ref.name == spec:  # the module itself
        return resolved(me, ref, (target,), confidence=confidence, module=True)
    sym = table.top_level(target, ref.name)
    if sym is None:  # a constant or macro: the module is what is in scope
        return resolved(me, ref, (target,), confidence=confidence, module=True)
    return resolved(me, ref, (target,), confidence=confidence, symbol=sym.qualified_name)
