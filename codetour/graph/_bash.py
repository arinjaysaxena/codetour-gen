"""Import resolution for shell scripts: ``source lib/util.sh`` and ``. ./lib/util.sh``.

The path of a ``source`` command is relative to the directory the script is run from, which is
rarely known, so it is looked for beside the importing file and then from the repository root;
``./`` and ``../`` prefixes are honoured. A path that is computed (``"$(dirname "$0")/lib/x.sh"``,
``"$ROOT/lib/x.sh"``) reaches the parser as its literal tail behind a ``$``; its tail is looked
for in the same two places and, failing that, in any directory that ends with it, which is a
medium-confidence match. A literal path that names no file of the repository is unresolved; a
computed one is external, as nothing can be said about where it points.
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
from codetour.parse.models import FileParse, Reference


def _shared_prefix(a: str, b: str) -> int:
    count = 0
    for x, y in zip(a.split("/"), b.split("/"), strict=False):
        if x != y:
            break
        count += 1
    return count


def resolve_bash(importer: FileParse, ref: Reference, index: RepoIndex) -> ResolvedImport:
    me = importer.path
    raw = (ref.module or ref.name).strip()
    dynamic = raw.startswith("$")
    path = raw[1:] if dynamic else raw
    if not path or path.startswith("~"):
        return external(me, ref)
    path = path.lstrip("/") if dynamic else path
    here = posixpath.dirname(me)
    candidates = [posixpath.normpath(posixpath.join(here, path)), posixpath.normpath(path)]
    for candidate in dict.fromkeys(candidates):
        if candidate in index.files and candidate != me and not candidate.startswith(".."):
            return resolved(me, ref, (candidate,), module=True)
    tail = posixpath.normpath(path).lstrip("./")
    if dynamic or not path.startswith(("/", "../")):
        nested = sorted(
            (p for p in index.files if p != me and tail and p.endswith("/" + tail)),
            key=lambda p: (-_shared_prefix(p, me), p),
        )
        if nested:  # a script sourced from a sub-project, or through a computed directory
            return resolved(me, ref, (nested[0],), confidence=Confidence.MEDIUM, module=True)
    if dynamic or path.startswith("/"):
        return external(me, ref)
    return unresolved(me, ref, f"no file {path!r} beside the script or at the repository root")
