"""Import resolution for Elixir: ``alias``, ``import``, ``require`` and ``use`` of project modules.

Mix projects lay a module out as the snake-cased path of its name (``Shop.Orders`` is
``lib/shop/orders.ex``), so the conventional path is tried first. A module in an unconventional
file is found through the symbol table when exactly one file declares it. Everything else is a
dependency or part of the standard library.
"""

from __future__ import annotations

import re

from codetour.graph.models import Confidence, ResolvedImport, external, resolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference

_ACRONYM = re.compile(r"([A-Z]+)([A-Z][a-z])")
_HUMP = re.compile(r"([a-z\d])([A-Z])")
_EXTENSIONS = (".ex", ".exs")


def snake_case(segment: str) -> str:
    """``OrderController`` -> ``order_controller``, ``HTTPClient`` -> ``http_client``."""
    return _HUMP.sub(r"\1_\2", _ACRONYM.sub(r"\1_\2", segment)).lower()


def module_path(module: str) -> str:
    """The conventional relative path of a module: ``Shop.Orders`` -> ``shop/orders.ex``."""
    return "/".join(snake_case(part) for part in module.split(".") if part) + ".ex"


def _conventional(index: RepoIndex, module: str) -> list[str]:
    wanted = module_path(module)
    return sorted(
        p
        for p in index.files
        if p.endswith(_EXTENSIONS) and (p == wanted or p.endswith("/" + wanted))
    )


def _declared_in(table: SymbolTable, path: str, name: str) -> str | None:
    sym = table.top_level(path, name)
    return sym.qualified_name if sym is not None else None


def resolve_elixir(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    module = f"{ref.module}.{ref.name}" if ref.module else ref.name
    files = [p for p in _conventional(index, module) if p != me]
    if len(files) == 1:
        symbol = _declared_in(table, files[0], ref.name)
        return resolved(me, ref, (files[0],), symbol=symbol, module=symbol is None)
    if len(files) > 1:  # several apps of an umbrella project: the closest one wins
        files.sort(key=lambda p: (-_shared_prefix(p, me), p))
        symbol = _declared_in(table, files[0], ref.name)
        return resolved(
            me, ref, (files[0],), confidence=Confidence.MEDIUM, symbol=symbol, module=symbol is None
        )
    declaring = sorted(
        e.path
        for e in table.named(ref.name)
        if e.symbol.parent is None
        and e.path != me
        and e.path.endswith(_EXTENSIONS)
        and e.symbol.kind.value in ("class", "trait")
    )
    if len(declaring) == 1:
        return resolved(
            me,
            ref,
            (declaring[0],),
            confidence=Confidence.MEDIUM,
            symbol=_declared_in(table, declaring[0], ref.name),
        )
    return external(me, ref)


def _shared_prefix(a: str, b: str) -> int:
    count = 0
    for x, y in zip(a.split("/"), b.split("/"), strict=False):
        if x != y:
            break
        count += 1
    return count
