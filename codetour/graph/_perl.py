"""Import resolution for Perl: ``use Shop::Util;`` is the file ``Shop/Util.pm`` on ``@INC``.

The search path is what ``use lib`` of the importing file adds (``use lib 'lib'`` counts from the
repository root, a path under ``$FindBin::Bin`` or ``$Bin`` from the importer's directory), then
the conventional ``lib/``, the repository root and ``local/lib``. ``require "x/y.pl"`` names a
file and is searched along the same path and in the importer's own directory. A file found only
by the tail of its path (a sub-project of a monorepo) is medium confidence. A module that no
file provides may still be a package declared in the importing file; anything else is a CPAN or
core module and external, except when its top-level namespace is a directory of the repository,
which makes it unresolved.

A file that provides the package of the same name binds that package, so ``use parent`` and
``Shop::Order->new`` reach its class and its inherited methods.
"""

from __future__ import annotations

import posixpath

from codetour.graph.models import (
    Confidence,
    ResolvedImport,
    external,
    resolved,
    unresolved,
)
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference, RefKind, SymbolKind

_ROOTS = ("lib", "", "local/lib")
_SCRIPT_DIR_VARS = ("$FindBin::RealBin", "$FindBin::Bin", "$RealBin", "$Bin")
_FILE_SUFFIXES = (".pm", ".pl", ".t", ".psgi")


def _is_file_path(module: str) -> bool:
    return "/" in module or module.endswith(_FILE_SUFFIXES)


def _relative(name: str) -> str:
    return posixpath.normpath(name) if name else ""


def _lib_dirs(importer: FileParse) -> list[str]:
    """The directories that ``use lib`` statements of the file add, in source order."""
    here = posixpath.dirname(importer.path)
    out: list[str] = []
    for ref in importer.references:
        if ref.kind is not RefKind.IMPORT or ref.name != "lib" or not ref.module:
            continue
        for raw in ref.module.split():
            directory = raw.strip()
            for var in _SCRIPT_DIR_VARS:
                if directory == var or directory.startswith(var + "/"):
                    out.append(_relative(posixpath.join(here, directory[len(var) :].lstrip("/"))))
                    break
            else:
                if directory.startswith("$"):
                    continue  # computed at run time
                out.append(_relative(directory))
                if here:
                    out.append(_relative(posixpath.join(here, directory)))
    return [d for d in dict.fromkeys(out) if not d.startswith("..")]


def _search_path(importer: FileParse, *, with_own_dir: bool) -> list[str]:
    roots = [*_lib_dirs(importer), *_ROOTS]
    if with_own_dir:
        roots.append(posixpath.dirname(importer.path))
    return list(dict.fromkeys(roots))


def _file_names(module: str) -> list[str]:
    if _is_file_path(module):
        return [module.removeprefix("./")]
    base = module.replace("::", "/").replace("'", "/")
    return [base + ".pm"]


def _nearest(names: list[str], me: str, index: RepoIndex) -> str | None:
    """A file whose path ends with one of ``names``: the longest path shared with the importer."""
    nested = [
        p
        for p in index.files
        if p != me and any(p.endswith("/" + n) for n in names if not n.startswith("/"))
    ]
    if not nested:
        return None

    def shared(path: str) -> int:
        count = 0
        for a, b in zip(path.split("/"), me.split("/"), strict=False):
            if a != b:
                break
            count += 1
        return count

    return min(nested, key=lambda p: (-shared(p), p))


def _package_class(module: str, file: str, table: SymbolTable) -> str | None:
    """The class that the package ``module`` of ``file`` became, if the file declares it."""
    name = module.rsplit("::", 1)[-1]
    sym = table.top_level(file, name)
    if sym is not None and sym.kind is SymbolKind.CLASS:
        return sym.qualified_name
    return None


def _bound(
    me: str,
    ref: Reference,
    module: str,
    target: str,
    confidence: Confidence,
    table: SymbolTable,
) -> ResolvedImport:
    symbol = None if _is_file_path(module) else _package_class(module, target, table)
    if symbol is not None:
        return resolved(me, ref, (target,), confidence=confidence, symbol=symbol)
    return resolved(me, ref, (target,), confidence=confidence, module=True)


def resolve_perl(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    if ref.name == "lib":  # ``use lib`` only extends the search path
        return external(me, ref)
    module = (ref.module or ref.name).strip()
    names = _file_names(module)
    file_form = _is_file_path(module)
    for root in _search_path(importer, with_own_dir=file_form):
        for name in names:
            candidate = posixpath.normpath(posixpath.join(root, name)) if root else name
            if candidate in index.files and candidate != me:
                return _bound(me, ref, module, candidate, Confidence.HIGH, table)
    nested = _nearest(names, me, index)
    if nested is not None:
        return _bound(me, ref, module, nested, Confidence.MEDIUM, table)
    if file_form:
        return external(me, ref)
    own = _package_class(module, me, table)
    if own is not None:  # ``use parent -norequire, 'Shop::Base'`` of a package in this very file
        return resolved(me, ref, (me,), symbol=own)
    head = module.split("::", 1)[0]
    if "::" in module and any(index.dir_exists(posixpath.join(r, head)) for r in _ROOTS):
        return unresolved(me, ref, f"no file {names[0]!r} on the module search path")
    return external(me, ref)
