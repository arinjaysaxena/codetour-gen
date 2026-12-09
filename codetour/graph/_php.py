"""Import resolution for PHP: ``use`` statements mapped to files through PSR-4 autoloading.

``composer.json`` declares which namespace prefix lives in which directory. Without one, the
namespace is matched against directories by its trailing segments (dropping the vendor and
application prefix), and such a match is never ``high`` confidence.
"""

from __future__ import annotations

import json
import posixpath

from codetour.graph.models import Confidence, ResolvedImport, external, resolved
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference

_EXT = ".php"


def psr4_map(composer_json: str) -> dict[str, list[str]]:
    """Namespace prefix (no trailing backslash) -> directories, from autoload and autoload-dev."""
    try:
        data = json.loads(composer_json)
    except ValueError:
        return {}
    out: dict[str, list[str]] = {}
    if not isinstance(data, dict):
        return out
    for section in ("autoload", "autoload-dev"):
        block = data.get(section)
        psr4 = block.get("psr-4") if isinstance(block, dict) else None
        if not isinstance(psr4, dict):
            continue
        for prefix, dirs in psr4.items():
            values = [dirs] if isinstance(dirs, str) else dirs
            if isinstance(values, list):
                out.setdefault(str(prefix).rstrip("\\"), []).extend(
                    str(d).strip("/") for d in values if isinstance(d, str)
                )
    return out


def _psr4_file(index: RepoIndex, importer: str, namespace: str, name: str) -> str | None:
    found = index.nearest_config("composer.json", importer)
    if found is None:
        return None
    base, text = found
    full = f"{namespace}\\{name}" if namespace else name
    best: tuple[int, str, list[str]] | None = None
    for prefix, dirs in psr4_map(text).items():
        if (full == prefix or full.startswith(prefix + "\\") or prefix == "") and (
            best is None or len(prefix) > best[0]
        ):
            best = (len(prefix), prefix, dirs)
    if best is None:
        return None
    _, prefix, dirs = best
    rest = full[len(prefix) :].lstrip("\\").replace("\\", "/")
    for directory in dirs:
        candidate = posixpath.normpath(posixpath.join(base, directory, rest + _EXT))
        if candidate in index.files:
            return candidate
    return None


def _suffix_file(index: RepoIndex, namespace: str, name: str) -> str | None:
    segments = [s for s in namespace.split("\\") if s]
    for start in range(len(segments) + 1):
        tail = "/".join([*segments[start:], name]) + _EXT
        matches = sorted(p for p in index.files if p == tail or p.endswith("/" + tail))
        if matches:
            return matches[0]
    return None


def resolve_php(
    importer: FileParse, ref: Reference, index: RepoIndex, table: SymbolTable
) -> ResolvedImport:
    me = importer.path
    namespace = (ref.module or "").strip("\\")
    target = _psr4_file(index, me, namespace, ref.name)
    confidence = Confidence.HIGH
    if target is None:
        target = _suffix_file(index, namespace, ref.name)
        confidence = Confidence.MEDIUM
    if target is None:
        return external(me, ref)
    sym = table.top_level(target, ref.name)
    if sym is None:
        confidence = Confidence.MEDIUM
    return resolved(
        me, ref, (target,), confidence=confidence, symbol=sym.qualified_name if sym else None
    )
