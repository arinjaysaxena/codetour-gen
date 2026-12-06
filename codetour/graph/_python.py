"""Import resolution for Python: absolute and relative imports over the repository's packages."""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference

SOURCE_ROOTS = ("", "src", "lib")


def _module_files(index: RepoIndex, base: str) -> str | None:
    return index.first_existing((f"{base}.py", f"{base}.pyi", posixpath.join(base, "__init__.py")))


def _join(*parts: str) -> str:
    return posixpath.join(*(p for p in parts if p))


def _candidate_bases(importer: str, module: str) -> tuple[list[str], bool]:
    """Prefixes (no extension) a dotted module could live at, and whether it is relative."""
    stripped = module.lstrip(".")
    dots = len(module) - len(stripped)
    rest = stripped.replace(".", "/") if stripped else ""
    if dots:
        directory = posixpath.dirname(importer)
        for _ in range(dots - 1):
            directory = posixpath.dirname(directory)
        return [_join(directory, rest)], True
    return [_join(root, rest) for root in SOURCE_ROOTS], False


def _is_first_party(index: RepoIndex, module: str) -> bool:
    """True when the top-level package of ``module`` exists in the repository."""
    top = module.lstrip(".").split(".")[0]
    return any(
        index.dir_exists(_join(root, top)) or index.exists(_join(root, f"{top}.py"))
        for root in SOURCE_ROOTS
    )


def resolve_python(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    module = ref.module or ref.name
    bases, relative = _candidate_bases(importer.path, module)
    me = importer.path
    whole_module = ref.module is None or ref.name == ref.module  # `import a.b`

    module_file = next((f for f in (_module_files(index, b) for b in bases) if f), None)
    if whole_module or ref.name == "*":
        if module_file is not None:
            return resolved(me, ref, (module_file,), module=True)
        return _missing(me, ref, relative, bases, index)

    # `from pkg import name`: name is a symbol of pkg/__init__.py or a submodule of pkg
    if module_file is not None:
        sym = table.top_level(module_file, ref.name)
        if sym is not None:
            return resolved(me, ref, (module_file,), symbol=sym.qualified_name)
    submodule = next(
        (f for f in (_module_files(index, _join(b, ref.name)) for b in bases) if f), None
    )
    if submodule is not None:
        return resolved(me, ref, (submodule,), module=True)
    if module_file is not None:
        return resolved(
            me,
            ref,
            (module_file,),
            confidence=Confidence.MEDIUM,
            note=f"{ref.name!r} is not defined in the module (variable, re-export or dynamic)",
        )
    return _missing(me, ref, relative, bases, index)


def _missing(
    importer: str, ref: Reference, relative: bool, bases: list[str], index: RepoIndex
) -> ResolvedImport:
    if relative or _is_first_party(index, ref.module or ref.name):
        return unresolved(importer, ref, f"cannot find module {ref.module or ref.name!r}")
    return external(importer, ref)
