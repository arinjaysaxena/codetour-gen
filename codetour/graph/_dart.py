"""Import resolution for Dart: ``package:`` URIs, relative paths and ``dart:`` libraries.

``package:shop/models/order.dart`` names the package declared by a ``pubspec.yaml`` and a path
below its ``lib`` directory, so it is only internal when a pubspec of the repository declares
that package (any other package is a dependency). A relative URI is resolved against the
importing file. ``dart:`` libraries are the SDK.
"""

from __future__ import annotations

import posixpath
import re

from codetour.graph.models import ResolvedImport, external, resolved, unresolved
from codetour.graph.repo_index import RepoIndex
from codetour.parse.models import FileParse, Reference

_NAME = re.compile(r"^name\s*:\s*['\"]?([A-Za-z0-9_]+)", re.MULTILINE)


def _package_roots(index: RepoIndex) -> dict[str, str]:
    """Package name -> directory of the pubspec that declares it ('' is the repository root)."""
    roots: dict[str, str] = {}
    for path, text in sorted(index.configs.items()):
        if posixpath.basename(path) != "pubspec.yaml":
            continue
        match = _NAME.search(text)
        if match:
            roots.setdefault(match.group(1), posixpath.dirname(path))
    return roots


def resolve_dart(importer: FileParse, ref: Reference, index: RepoIndex) -> ResolvedImport:
    me = importer.path
    spec = (ref.module or ref.name).strip()
    if spec.startswith("dart:"):
        return external(me, ref)
    if spec.startswith("package:"):
        package, _, rest = spec.removeprefix("package:").partition("/")
        root = _package_roots(index).get(package)
        if root is None:
            return external(me, ref)
        target = posixpath.normpath(posixpath.join(root, "lib", rest))
        if target in index.files:
            return resolved(me, ref, (target,), module=True)
        return unresolved(me, ref, f"no Dart file {target!r} in package {package!r}")
    if "://" in spec:
        return external(me, ref)
    target = posixpath.normpath(posixpath.join(posixpath.dirname(me), spec))
    if target in index.files:
        return resolved(me, ref, (target,), module=True)
    return unresolved(me, ref, f"no Dart file {target!r} for import {spec!r}")
