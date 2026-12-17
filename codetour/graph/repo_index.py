"""What the resolvers need to know about the repository layout, independent of the disk."""

from __future__ import annotations

import os
import posixpath
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from codetour.scan.walker import IGNORED_DIRS

CONFIG_NAMES = frozenset(
    {
        "tsconfig.json",
        "jsconfig.json",
        "go.mod",
        "Cargo.toml",
        "pyproject.toml",
        "composer.json",
        "pubspec.yaml",
    }
)
_MAX_CONFIG_BYTES = 256 * 1024


class RepoIndex:
    """Source file paths (POSIX, repo-relative) plus the text of the build configs that matter."""

    def __init__(self, files: Iterable[str], configs: Mapping[str, str] | None = None) -> None:
        self.files: frozenset[str] = frozenset(files)
        self.configs: dict[str, str] = dict(configs or {})
        self._dirs: dict[str, list[str]] = {}
        self._by_stem: dict[str, list[str]] = {}
        for path in sorted(self.files):
            self._dirs.setdefault(posixpath.dirname(path), []).append(path)
            self._by_stem.setdefault(posixpath.splitext(posixpath.basename(path))[0], []).append(
                path
            )

    @classmethod
    def from_repo(cls, root: str | Path, files: Iterable[str]) -> RepoIndex:
        root_path = Path(root)
        configs: dict[str, str] = {}
        for current, dirs, names in os.walk(root_path):
            dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS and not d.startswith("."))
            for name in names:
                if name not in CONFIG_NAMES:
                    continue
                full = Path(current) / name
                if full.stat().st_size > _MAX_CONFIG_BYTES:
                    continue
                rel = full.relative_to(root_path).as_posix()
                try:
                    configs[rel] = full.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
        return cls(files, configs)

    def exists(self, path: str) -> bool:
        return path in self.files

    def first_existing(self, candidates: Iterable[str]) -> str | None:
        for candidate in candidates:
            if candidate in self.files:
                return candidate
        return None

    def in_dir(self, directory: str) -> list[str]:
        """Source files directly inside ``directory`` ('' is the repository root)."""
        return list(self._dirs.get(directory, ()))

    def dir_exists(self, directory: str) -> bool:
        prefix = f"{directory}/" if directory else ""
        return any(d == directory or d.startswith(prefix) for d in self._dirs)

    def with_stem(self, stem: str) -> list[str]:
        return list(self._by_stem.get(stem, ()))

    def nearest_config(self, name: str, from_path: str) -> tuple[str, str] | None:
        """Closest ``name`` config at or above ``from_path``'s directory: (directory, text)."""
        directory = posixpath.dirname(from_path)
        while True:
            key = posixpath.join(directory, name) if directory else name
            if key in self.configs:
                return directory, self.configs[key]
            if not directory:
                return None
            directory = posixpath.dirname(directory)


_JSONC_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.DOTALL)
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def strip_jsonc(text: str) -> str:
    """Remove comments and trailing commas so tsconfig-style JSON can be parsed with ``json``."""

    def keep_strings(match: re.Match[str]) -> str:
        token = match.group(0)
        return token if token.startswith('"') else ""

    without_comments = _JSONC_TOKEN.sub(keep_strings, text)
    return _TRAILING_COMMA.sub(r"\1", without_comments)
