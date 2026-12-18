"""Import resolution for Zig: ``@import("path.zig")`` and the members taken from it.

A string that ends in ``.zig`` is a file relative to the importing file. Anything else
(``"std"``, ``"builtin"``, a module declared in ``build.zig``) is not a file of the repository
and is treated as external. ``const Order = @import("order.zig").Order;`` binds a declaration of
the imported file; ``const order = @import("order.zig");`` binds the file itself.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference


def resolve_zig(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    spec = (ref.module or ref.name).strip()
    if not spec.endswith(".zig"):
        return external(me, ref)
    target = posixpath.normpath(posixpath.join(posixpath.dirname(me), spec))
    if target not in index.files:
        return unresolved(me, ref, f"no Zig file {target!r} for import {spec!r}")
    if ref.name == spec:  # the file itself
        return resolved(me, ref, (target,), module=True)
    sym = table.top_level(target, ref.name)
    if sym is None:  # a member the file does not declare directly: bind the file
        return resolved(me, ref, (target,), module=True)
    return resolved(me, ref, (target,), symbol=sym.qualified_name)
