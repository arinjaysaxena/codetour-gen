"""Import resolution for Kotlin and Scala: dotted names matched against directory-laid packages.

Neither language requires a file to be named after its class, so a name is looked up through the
symbol table among the files whose directory mirrors the package.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference


def _package_files(index: RepoIndex, package: str, ext: str) -> list[str]:
    suffix = package.replace(".", "/")
    return sorted(
        p
        for p in index.files
        if p.endswith(ext)
        and (posixpath.dirname(p) == suffix or posixpath.dirname(p).endswith("/" + suffix))
    )


def _declaring(
    index: RepoIndex, table: SymbolTable, package: str, name: str, ext: str
) -> tuple[str, str] | None:
    """A file of ``package`` that declares ``name`` at top level, plus the symbol's name."""
    for path in _package_files(index, package, ext):
        sym = table.top_level(path, name)
        if sym is not None:
            return path, sym.qualified_name
    return None


def resolve_kotlin(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable, ext: str = ".kt"
) -> ResolvedImport:
    """Resolve an import of a ``.kt`` file; ``ext`` selects the sibling language (``.scala``)."""
    me = importer.path
    module = ref.module or ""
    if ref.name == "*":  # ``import a.b.*`` (a package) or ``import a.b.C.*`` (members of C)
        files = _package_files(index, module, ext)
        if files:
            return resolved(
                me, ref, tuple(files), confidence=Confidence.MEDIUM, note="wildcard import"
            )
        package, _, owner = module.rpartition(".")
        found = _declaring(index, table, package, owner, ext) if owner[:1].isupper() else None
        if found is not None:
            return resolved(me, ref, (found[0],), confidence=Confidence.MEDIUM, symbol=found[1])
        return external(me, ref)

    package, _, _ = module.rpartition(".")
    found = _declaring(index, table, package, ref.name, ext)
    if found is not None:
        return resolved(me, ref, (found[0],), symbol=found[1])
    # ``import a.b.Outer.Inner``: the last segment is a member of a class.
    outer_package, _, owner = package.rpartition(".")
    owner_found = (
        _declaring(index, table, outer_package, owner, ext) if owner[:1].isupper() else None
    )
    if owner_found is not None:
        member = f"{owner_found[1]}.{ref.name}"
        confidence = Confidence.HIGH if table.lookup(owner_found[0], member) else Confidence.MEDIUM
        return resolved(
            me,
            ref,
            (owner_found[0],),
            confidence=confidence,
            symbol=member if confidence is Confidence.HIGH else owner_found[1],
        )
    return external(me, ref)
