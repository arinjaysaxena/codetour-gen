"""Content-hash keyed cache for per-file analysis results.

Entries live under ``<root>/<namespace>/<hash[:2]>/<hash>.json``. The namespace encodes the
schema version of whatever is stored (for example ``parse-v1``), so a format change simply
starts a fresh namespace instead of ever reading stale data. A corrupt or unreadable entry is
treated as a miss, and writes are atomic so concurrent workers never see a partial file.
"""

from __future__ import annotations

import contextlib
import os
import re
import tempfile
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

M = TypeVar("M", bound=BaseModel)

_HASH_RE = re.compile(r"^[0-9a-f]{16,128}$")
_NAMESPACE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class ParseCache:
    def __init__(self, root: str | Path, namespace: str) -> None:
        if not _NAMESPACE_RE.match(namespace):
            raise ValueError(f"invalid cache namespace {namespace!r}")
        self.directory = Path(root) / namespace
        self.hits = 0
        self.misses = 0

    def _path(self, content_hash: str) -> Path:
        if not _HASH_RE.match(content_hash):
            raise ValueError(f"invalid content hash {content_hash!r}")
        return self.directory / content_hash[:2] / f"{content_hash}.json"

    def get(self, content_hash: str, model: type[M]) -> M | None:
        """Return the cached value, or None on a miss or when the entry no longer validates."""
        path = self._path(content_hash)
        try:
            raw = path.read_text(encoding="utf-8")
            value = model.model_validate_json(raw)
        except (OSError, ValidationError, ValueError):
            self.misses += 1
            return None
        self.hits += 1
        return value

    def put(self, content_hash: str, value: BaseModel) -> None:
        """Store a value atomically. Failure to write is non-fatal: the cache is an optimisation."""
        path = self._path(content_hash)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(value.model_dump_json())
                os.replace(tmp_name, path)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_name)
                raise
        except OSError:
            return

    def clear(self) -> int:
        """Delete every entry in this namespace and return how many were removed."""
        removed = 0
        if not self.directory.is_dir():
            return 0
        for entry in self.directory.rglob("*.json"):
            with contextlib.suppress(OSError):
                entry.unlink()
                removed += 1
        return removed
