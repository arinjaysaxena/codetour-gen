"""Import resolution for F#: ``open Shop.Model`` and qualified uses such as ``Money.format``.

F# does not tie a module or namespace to a file name or a directory: a file declares its own
``namespace Shop`` or ``module Shop.Money``, and the project file orders the compilation. The
parser records what each file declares, so a name (``Shop.Money``, or ``Money`` when it is used as
a qualifier) is looked for in this order:

1. a module or type of that name declared inside the importing file: ``high``;
2. the files that declare exactly that namespace or module: ``high``. Every file of a namespace is
   a target, which is how ``open Shop`` brings in what the files of ``namespace Shop`` define;
3. for a bare name, the only file whose declared module ends with it (``Money`` for
   ``module Shop.Money``), or the one beside the importer: ``medium``;
4. a file named after it (``Money.fs``), in the importer's directory or the only one: ``medium``;
5. the only other file with a module or type of that name declared inside it: ``medium``;
6. every file of a directory of that name, for a namespace spread over a folder: ``medium``.

Anything else belongs to the .NET libraries or a NuGet package and is external.
"""

from __future__ import annotations

import posixpath
from collections.abc import Mapping

from codetour.graph._kotlin import package_files
from codetour.graph.models import Confidence, ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference, SymbolKind

_EXTS = (".fs", ".fsx")
_NAMEABLE = frozenset({SymbolKind.CLASS, SymbolKind.STRUCT, SymbolKind.ENUM, SymbolKind.INTERFACE})


def _is_source(path: str) -> bool:
    return path.endswith(_EXTS)


def _nearest(candidates: list[str], me: str) -> str | None:
    """The file in the importer's directory, else the only candidate."""
    here = posixpath.dirname(me)
    beside = [p for p in candidates if posixpath.dirname(p) == here]
    if len(beside) == 1:
        return beside[0]
    return candidates[0] if len(candidates) == 1 else None


def _declaring(module: str, me: str, parses: Mapping[str, FileParse]) -> list[str]:
    return sorted(
        p for p, parse in parses.items() if p != me and _is_source(p) and module in parse.declares
    )


def _ending_with(module: str, me: str, parses: Mapping[str, FileParse]) -> list[str]:
    suffix = "." + module
    return sorted(
        p
        for p, parse in parses.items()
        if p != me and _is_source(p) and any(d.endswith(suffix) for d in parse.declares)
    )


def _declared_inside(name: str, me: str, table: SymbolTable) -> tuple[str, str, Confidence] | None:
    own = table.top_level(me, name)
    if own is not None and own.kind in _NAMEABLE:
        return me, own.qualified_name, Confidence.HIGH
    elsewhere = [
        e
        for e in table.named(name)
        if e.symbol.parent is None
        and e.symbol.kind in _NAMEABLE
        and e.path != me
        and _is_source(e.path)
    ]
    modules = [e for e in elsewhere if e.symbol.kind is SymbolKind.CLASS]
    chosen = modules if len(elsewhere) > 1 and len(modules) == 1 else elsewhere
    if len(chosen) == 1:
        return chosen[0].path, chosen[0].symbol.qualified_name, Confidence.MEDIUM
    return None


def resolve_fsharp(
    importer: FileParse,
    ref: Reference,
    index: RepoIndex,
    table: SymbolTable,
    parses: Mapping[str, FileParse],
) -> ResolvedImport:
    me = importer.path
    module = (ref.module or ref.name).strip()
    last = module.rpartition(".")[2]
    inside = _declared_inside(last, me, table)
    if inside is not None and inside[0] == me:
        return resolved(me, ref, (me,), symbol=inside[1])
    exact = _declaring(module, me, parses)
    if exact:
        return resolved(me, ref, tuple(exact), module=True)
    if "." not in module:
        ending = _ending_with(module, me, parses)
        target = _nearest(ending, me)
        if target is not None:
            return resolved(me, ref, (target,), confidence=Confidence.MEDIUM, module=True)
        if ending:
            return unresolved(me, ref, f"{len(ending)} files declare a module ending in {module!r}")
    stems = sorted(p for p in index.with_stem(last) if _is_source(p) and p != me)
    if stems:
        target = _nearest(stems, me)
        if target is None:
            return unresolved(me, ref, f"{len(stems)} files could define module {module!r}")
        return resolved(me, ref, (target,), confidence=Confidence.MEDIUM, module=True)
    if inside is not None:
        return resolved(me, ref, (inside[0],), confidence=inside[2], symbol=inside[1])
    files = [p for ext in _EXTS for p in package_files(index, last, ext) if p != me]
    if files:
        return resolved(
            me,
            ref,
            tuple(sorted(files)),
            confidence=Confidence.MEDIUM,
            module=True,
            note="namespace by directory",
        )
    return external(me, ref)
