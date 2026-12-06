"""Import resolution for Rust: ``crate::``/``self::``/``super::`` paths and ``mod`` declarations."""

from __future__ import annotations

import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference

_ROOT_FILES = ("main.rs", "lib.rs")


def _crate_src_dir(index: RepoIndex, importer: str) -> str | None:
    """The ``src`` directory of the crate that contains ``importer``."""
    found = index.nearest_config("Cargo.toml", importer)
    if found is not None:
        directory = posixpath.join(found[0], "src") if found[0] else "src"
        return directory
    parts = importer.split("/")
    if "src" in parts:
        return "/".join(parts[: parts.index("src") + 1])
    return None


def _module_path_of(importer: str, src: str) -> list[str]:
    rel = posixpath.relpath(importer, src) if src else importer
    stem = posixpath.splitext(rel)[0]
    parts = [p for p in stem.split("/") if p]
    if parts and parts[-1] in ("main", "lib", "mod"):
        parts.pop()
    return parts


def _module_file(index: RepoIndex, src: str, segments: list[str]) -> str | None:
    if not segments:
        return index.first_existing(posixpath.join(src, f) for f in _ROOT_FILES)
    base = posixpath.join(src, *segments)
    return index.first_existing((f"{base}.rs", posixpath.join(base, "mod.rs")))


def resolve_rust(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    src = _crate_src_dir(index, me)
    if src is None:
        return external(me, ref)
    current = _module_path_of(me, src)
    spec = (ref.module or ref.name).split("::")
    head, rest = spec[0], spec[1:]

    if head == "crate":
        base: list[str] = []
    elif head == "self":
        base = list(current)
    elif head == "super":
        base = list(current)
        rest = spec[1:]
        base = base[:-1]
        while rest and rest[0] == "super":
            base = base[:-1]
            rest = rest[1:]
    else:
        # `mod db;` or a path whose first segment is a child module; otherwise an external crate
        if _module_file(index, src, [*current, head]) is None:
            if ref.module == ref.name:  # a `mod x;` declaration always names a local file
                return unresolved(me, ref, f"no file for module {head!r}")
            return external(me, ref)
        base, rest = list(current), spec

    segments = [*base, *rest]
    wanted = [] if ref.name == "*" else [ref.name]
    return _bind(index, table, me, ref, src, segments, wanted)


def _bind(
    index: RepoIndex,
    table: SymbolTable,
    me: str,
    ref: Reference,
    src: str,
    segments: list[str],
    wanted: list[str],
) -> ResolvedImport:
    is_mod_decl = ref.module == ref.name  # `mod db;`
    if is_mod_decl:
        file = _module_file(index, src, segments)
        if file is not None:
            return resolved(me, ref, (file,), module=True)
        return unresolved(me, ref, f"no file for module {'::'.join(segments)!r}")

    file = _module_file(index, src, segments)
    if file is not None:
        if not wanted:
            return resolved(me, ref, (file,), module=True)
        sym = table.top_level(file, wanted[0])
        if sym is not None:
            return resolved(me, ref, (file,), symbol=sym.qualified_name)
        sub = _module_file(index, src, [*segments, wanted[0]])
        if sub is not None:
            return resolved(me, ref, (sub,), module=True)
        return resolved(
            me,
            ref,
            (file,),
            confidence=Confidence.MEDIUM,
            note=f"{wanted[0]!r} not defined at module top level",
        )
    # the path may run through inline modules (`mod a { mod b {} }`): fall back to the closest file
    for cut in range(len(segments) - 1, -1, -1):
        parent = _module_file(index, src, segments[:cut])
        if parent is not None and cut > 0:
            return resolved(
                me,
                ref,
                (parent,),
                confidence=Confidence.LOW,
                note=f"resolved only to {'::'.join(segments[:cut])!r}",
            )
    return unresolved(me, ref, f"cannot resolve {'::'.join(segments)!r}")
