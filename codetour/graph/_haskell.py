"""Import resolution for Haskell: ``import Shop.Models.Order`` is the file ``Shop/Models/Order.hs``.

A module name maps to a path below one of the source directories a Cabal or Stack project
conventionally uses (the repository root, ``src``, ``app``, ``lib``, ``exe``, ``executable``).
A path found only by its suffix (a source directory with another name, or a package of a
monorepo) is ``medium`` confidence. A module that matches no file belongs to ``base`` or a
dependency, and an import that lists names binds the declaration of that name when the module
declares it at the top level.
"""

from __future__ import annotations

from codetour.graph.models import Confidence, ResolvedImport, external, resolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference

_ROOTS = ("", "src/", "app/", "lib/", "exe/", "executable/")


def _module_file(module: str, index: RepoIndex) -> tuple[str, Confidence] | None:
    relative = module.replace(".", "/") + ".hs"
    for root in _ROOTS:
        if root + relative in index.files:
            return root + relative, Confidence.HIGH
    suffix = "/" + relative
    nested = sorted(p for p in index.files if p.endswith(suffix))
    if nested:
        return nested[0], Confidence.MEDIUM
    return None


def resolve_haskell(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    module = (ref.module or ref.name).strip()
    found = _module_file(module, index)
    if found is None or found[0] == me:
        return external(me, ref)
    target, confidence = found
    if ref.name == module:  # the module itself, under its name or alias
        return resolved(me, ref, (target,), confidence=confidence, module=True)
    sym = table.top_level(target, ref.name)
    if sym is None:  # a constructor, field or method: the module is what is in scope
        return resolved(me, ref, (target,), confidence=confidence, module=True)
    return resolved(me, ref, (target,), confidence=confidence, symbol=sym.qualified_name)
