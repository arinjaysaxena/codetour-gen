"""Import resolution for Go: import paths under the module path declared in go.mod."""

from __future__ import annotations

import posixpath
import re

from codetour.graph.models import ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.parse.models import FileParse, Reference

_MODULE_LINE = re.compile(r"^\s*module\s+(\S+)", re.MULTILINE)


def module_path(go_mod: str) -> str | None:
    match = _MODULE_LINE.search(go_mod)
    return match.group(1).strip('"') if match else None


def resolve_go(importer: FileParse, ref: Reference, index: RepoIndex) -> ResolvedImport:
    me = importer.path
    import_path = ref.module or ref.name
    found = index.nearest_config("go.mod", importer.path)
    mod = module_path(found[1]) if found else None
    if found is None or mod is None:
        return external(me, ref)
    if import_path != mod and not import_path.startswith(mod + "/"):
        return external(me, ref)
    relative = import_path[len(mod) :].lstrip("/")
    directory = posixpath.normpath(posixpath.join(found[0], relative)) if relative else found[0]
    directory = "" if directory == "." else directory
    files = [f for f in index.in_dir(directory) if f.endswith(".go") and not f.endswith("_test.go")]
    if not files:
        return unresolved(
            me, ref, f"no Go files in {directory or '.'!r} for import {import_path!r}"
        )
    return resolved(me, ref, tuple(sorted(files)), module=True)
