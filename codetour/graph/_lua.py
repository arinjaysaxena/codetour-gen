"""Import resolution for Lua: ``require("a.b")`` through ``package.path``.

A module name maps to ``a/b.lua`` or ``a/b/init.lua`` under the search roots. The conventional
roots are the repository root, ``src``, ``lua`` and ``lib`` (LuaRocks and Neovim layouts) and
the directory of the requiring file. A match found only by a path suffix is never ``high``
confidence; a name that matches no file is a rock or the standard library.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved
from codetour.graph.repo_index import RepoIndex
from codetour.parse.models import FileParse, Reference

_ROOTS = ("", "src", "lua", "lib")


def _candidates(module: str) -> tuple[str, str]:
    base = module.replace(".", "/")
    return base + ".lua", base + "/init.lua"


def _shared_prefix(a: str, b: str) -> int:
    count = 0
    for x, y in zip(a.split("/"), b.split("/"), strict=False):
        if x != y:
            break
        count += 1
    return count


def resolve_lua(importer: FileParse, ref: Reference, index: RepoIndex) -> ResolvedImport:
    me = importer.path
    module = (ref.module or ref.name).strip()
    names = _candidates(module)
    roots = [*_ROOTS, posixpath.dirname(me)]
    for root in roots:
        for name in names:
            candidate = posixpath.normpath(posixpath.join(root, name)) if root else name
            if candidate in index.files and candidate != me:
                return resolved(me, ref, (candidate,), module=True)
    nested = sorted(
        (p for p in index.files if p != me and any(p.endswith("/" + n) for n in names)),
        key=lambda p: (-_shared_prefix(p, me), p),
    )
    if nested:  # a rock or a sub-project vendored in a subdirectory of a monorepo
        return resolved(me, ref, (nested[0],), confidence=Confidence.MEDIUM, module=True)
    return external(me, ref)
