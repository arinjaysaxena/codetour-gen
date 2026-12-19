"""Import resolution for OCaml: a module ``Models`` is the file ``models.ml`` (or ``Models.ml``).

OCaml has no import statement: every module of the project (and of its libraries) can be named
anywhere, with ``open`` only changing what is in scope unqualified. So a reference to a module is
taken from the path that names it, reduced to its last component (``Shop.Models`` is ``Models``,
whatever the dune library wrapping it). A module with no file of that name may be declared inside
a file (``module Store = struct ... end``): the declaring file is used, the importing file first,
then the only other file in the repository that declares one. Anything else belongs to the
standard library or a dependency and is external.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference, SymbolKind

_Declared = tuple[str, str, Confidence]


def _module_files(module: str, me: str, index: RepoIndex) -> list[str]:
    """Files named after the module: ``models.ml`` and ``Models.ml`` (dune accepts both)."""
    stems = {module, module[:1].lower() + module[1:]}
    return sorted(
        {p for stem in stems for p in index.with_stem(stem) if p.endswith(".ml") and p != me}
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


def _declared_in(module: str, me: str, table: SymbolTable) -> _Declared | None:
    own = table.top_level(me, module)
    if own is not None and own.kind is SymbolKind.CLASS:
        return me, own.qualified_name, Confidence.HIGH
    elsewhere = [
        e
        for e in table.named(module)
        if e.symbol.parent is None and e.symbol.kind is SymbolKind.CLASS and e.path != me
    ]
    if len(elsewhere) == 1:
        return elsewhere[0].path, elsewhere[0].symbol.qualified_name, Confidence.MEDIUM
    return None


def resolve_ocaml(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    module = (ref.module or ref.name).strip()
    candidates = _module_files(module, me, index)
    if not candidates:
        declared = _declared_in(module, me, table)
        if declared is None:
            return external(me, ref)
        target, symbol, confidence = declared
        return resolved(me, ref, (target,), confidence=confidence, symbol=symbol)
    found = _nearest(candidates, me)
    if found is None:
        return unresolved(me, ref, f"{len(candidates)} files could define module {module!r}")
    target, confidence = found
    return resolved(me, ref, (target,), confidence=confidence, module=True)
