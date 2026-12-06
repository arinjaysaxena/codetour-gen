"""Import resolution for Java: fully qualified class names matched against file paths."""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference


def _class_file(index: RepoIndex, package: str, cls: str) -> str | None:
    """A ``cls.java`` whose directory ends with the package path (source roots vary)."""
    suffix = (package.replace(".", "/") + "/" if package else "") + cls + ".java"
    matches = [p for p in index.with_stem(cls) if p == suffix or p.endswith("/" + suffix)]
    return sorted(matches)[0] if matches else None


def _package_files(index: RepoIndex, package: str) -> list[str]:
    suffix = package.replace(".", "/")
    return sorted(
        p
        for p in index.files
        if p.endswith(".java")
        and (posixpath.dirname(p) == suffix or posixpath.dirname(p).endswith("/" + suffix))
    )


def resolve_java(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    module = ref.module or ""
    if ref.name == "*":
        files = _package_files(index, module)
        if files:
            return resolved(
                me, ref, tuple(files), confidence=Confidence.MEDIUM, note="wildcard import"
            )
        return external(me, ref)

    # `import a.b.C` -> package a.b, name C.  `import static a.b.C.m` -> module a.b.C, name m.
    direct = _class_file(index, module, ref.name)
    if direct is not None:
        return resolved(me, ref, (direct,), symbol=_top_symbol(table, direct, ref.name))
    package, _, owner = module.rpartition(".")
    owner_file = _class_file(index, package, owner) if owner[:1].isupper() else None
    if owner_file is not None:
        member = f"{owner}.{ref.name}"
        if table.lookup(owner_file, member) is not None:
            return resolved(me, ref, (owner_file,), symbol=member)
        return resolved(
            me,
            ref,
            (owner_file,),
            confidence=Confidence.MEDIUM,
            symbol=owner,
            note="static member not found",
        )
    return external(me, ref)


def _top_symbol(table: SymbolTable, path: str, name: str) -> str | None:
    sym = table.top_level(path, name)
    return sym.qualified_name if sym else None
