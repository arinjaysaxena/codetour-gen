"""Import resolution for C#: ``using`` directives matched against namespaces by directory layout.

C# does not tie a namespace to a file path, but projects follow the convention that the
namespace mirrors the folder tree below the root namespace. A namespace is therefore matched
against directories by its trailing segments, dropping leading segments (the project's root
namespace) one at a time. Such a match is never ``high`` confidence.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference

_EXT = ".cs"


def _namespace_files(index: RepoIndex, namespace: str) -> list[str]:
    segments = namespace.split(".")
    for start in range(len(segments)):
        suffix = "/".join(segments[start:])
        files = sorted(
            p
            for p in index.files
            if p.endswith(_EXT)
            and (posixpath.dirname(p) == suffix or posixpath.dirname(p).endswith("/" + suffix))
        )
        if files:
            return files
    return []


def _type_file(index: RepoIndex, name: str) -> str | None:
    matches = sorted(p for p in index.with_stem(name) if p.endswith(_EXT))
    return matches[0] if matches else None


def resolve_csharp(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    if ref.name == "*":  # ``using A.B;`` or ``using static A.B.C;``
        namespace = ref.module or ""
        files = _namespace_files(index, namespace)
        if files:
            return resolved(
                me, ref, tuple(files), confidence=Confidence.MEDIUM, note="namespace by directory"
            )
        owner_file = _type_file(index, namespace.rpartition(".")[2])
        if owner_file is not None:
            return resolved(
                me, ref, (owner_file,), confidence=Confidence.MEDIUM, note="static import"
            )
        return external(me, ref)
    # ``using Alias = A.B.Type;``
    target = _type_file(index, ref.name)
    if target is None:
        return external(me, ref)
    sym = table.top_level(target, ref.name)
    return resolved(
        me,
        ref,
        (target,),
        confidence=Confidence.HIGH if sym else Confidence.MEDIUM,
        symbol=sym.qualified_name if sym else None,
    )
