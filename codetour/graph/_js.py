"""Import resolution for TypeScript/JavaScript: relative paths and tsconfig paths."""

from __future__ import annotations

import json
import posixpath
from dataclasses import dataclass

from codetour.graph.models import Confidence, ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex, strip_jsonc
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference, RefKind

EXTENSIONS = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
_JS_TO_TS = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}
_MAX_REEXPORT_DEPTH = 4


@dataclass(frozen=True)
class PathMapping:
    """The slice of a tsconfig that affects module resolution."""

    base: str  # directory the mapping is relative to ('' is the repo root)
    paths: tuple[tuple[str, tuple[str, ...]], ...]

    def expand(self, specifier: str) -> list[str]:
        out: list[str] = []
        for pattern, targets in self.paths:
            if pattern.endswith("*"):
                prefix = pattern[:-1]
                if not specifier.startswith(prefix):
                    continue
                rest = specifier[len(prefix) :]
                out.extend(
                    posixpath.normpath(posixpath.join(self.base, t.replace("*", rest)))
                    for t in targets
                )
            elif pattern == specifier:
                out.extend(posixpath.normpath(posixpath.join(self.base, t)) for t in targets)
        return out


def load_path_mapping(index: RepoIndex, importer: str) -> PathMapping | None:
    for name in ("tsconfig.json", "jsconfig.json"):
        found = index.nearest_config(name, importer)
        if found is None:
            continue
        directory, text = found
        try:
            data = json.loads(strip_jsonc(text))
        except json.JSONDecodeError:
            continue
        options = data.get("compilerOptions") if isinstance(data, dict) else None
        if not isinstance(options, dict):
            continue
        base_url = options.get("baseUrl")
        base = (
            posixpath.normpath(posixpath.join(directory, base_url))
            if isinstance(base_url, str)
            else directory
        )
        raw = options.get("paths")
        pairs: list[tuple[str, tuple[str, ...]]] = []
        if isinstance(raw, dict):
            for pattern, targets in raw.items():
                if isinstance(pattern, str) and isinstance(targets, list):
                    pairs.append((pattern, tuple(t for t in targets if isinstance(t, str))))
        if pairs or isinstance(base_url, str):
            if isinstance(base_url, str):
                pairs.append(("*", ("*",)))
            return PathMapping(base, tuple(pairs))
    return None


def _file_for(index: RepoIndex, base: str) -> str | None:
    """Apply Node/TypeScript resolution to an extensionless-or-not path inside the repo."""
    base = posixpath.normpath(base)
    if base.startswith(".."):
        return None
    candidates = [base]
    stem, ext = posixpath.splitext(base)
    for replacement in _JS_TO_TS.get(ext, ()):
        candidates.append(stem + replacement)
    candidates.extend(base + e for e in EXTENSIONS)
    candidates.extend(posixpath.join(base, "index" + e) for e in EXTENSIONS)
    return index.first_existing(candidates)


def _find_module(index: RepoIndex, importer: str, specifier: str) -> tuple[str | None, bool]:
    """Returns (file, looked_internal)."""
    if specifier.startswith((".", "/")):
        base = posixpath.join(posixpath.dirname(importer), specifier)
        return _file_for(index, base), True
    mapping = load_path_mapping(index, importer)
    if mapping is not None:
        for candidate in mapping.expand(specifier):
            found = _file_for(index, candidate)
            if found is not None:
                return found, True
        if any(p != "*" and specifier.startswith(p.rstrip("*")) for p, _ in mapping.paths):
            return None, True  # matched an alias pattern but nothing is there
    return None, False


def _bind(
    table: SymbolTable,
    parses: dict[str, FileParse],
    index: RepoIndex,
    path: str,
    name: str,
    depth: int = 0,
) -> tuple[str, str | None] | None:
    """Where ``name`` is really defined, following barrel re-exports: (file, qualified name)."""
    sym = table.top_level(path, name)
    if sym is not None:
        return path, sym.qualified_name
    if depth >= _MAX_REEXPORT_DEPTH or path not in parses:
        return None
    for ref in parses[path].references:
        if ref.kind is not RefKind.IMPORT or ref.module is None:
            continue
        star = ref.name == ref.module  # `export * from './x'`
        reexport = ref.name == name and ref.alias in (None, name)
        if not (star or reexport):
            continue
        nxt, _ = _find_module(index, path, ref.module)
        if nxt is None:
            continue
        bound = _bind(table, parses, index, nxt, name, depth + 1)
        if bound is not None:
            return bound
    return None


def resolve_js(
    importer: FileParse,
    ref: Reference,
    index: RepoIndex,
    table: SymbolTable,
    parses: dict[str, FileParse],
) -> ResolvedImport:
    specifier = ref.module or ref.name
    path, internal = _find_module(index, importer.path, specifier)
    if path is None:
        if internal:
            return unresolved(importer.path, ref, f"cannot find {specifier!r}")
        return external(importer.path, ref)
    whole_module = ref.name in ("*", "default") or ref.name == ref.module
    if whole_module:
        return resolved(importer.path, ref, (path,), module=True)
    bound = _bind(table, parses, index, path, ref.name)
    if bound is None:
        return resolved(
            importer.path,
            ref,
            (path,),
            confidence=Confidence.MEDIUM,
            note=f"{ref.name!r} is not defined in the module",
        )
    target, qualified = bound
    confidence = Confidence.HIGH if target == path else Confidence.MEDIUM
    return resolved(importer.path, ref, (target,), confidence=confidence, symbol=qualified)
