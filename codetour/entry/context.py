"""What a detector gets to look at: one parsed file with its text, plus repository facts."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property

from codetour.parse.models import FileParse


@dataclass(frozen=True)
class RepoFacts:
    """Repository-wide facts: every analysed path and the dependencies declared in package.json."""

    paths: frozenset[str] = frozenset()
    manifests: Mapping[str, str] = field(default_factory=dict)

    @cached_property
    def js_dependencies(self) -> frozenset[str]:
        names: set[str] = set()
        for text in self.manifests.values():
            try:
                data = json.loads(text)
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            for key in ("dependencies", "devDependencies", "peerDependencies"):
                section = data.get(key)
                if isinstance(section, dict):
                    names.update(str(n) for n in section)
        return frozenset(names)


@dataclass(frozen=True)
class FileView:
    """One analysed file: its parse, its source text and the facts about the repository."""

    path: str
    parse: FileParse
    text: str
    facts: RepoFacts = field(default_factory=RepoFacts)

    @cached_property
    def modules(self) -> frozenset[str]:
        """Module specifiers imported by the file, as written."""
        return frozenset(r.module for r in self.parse.references if r.module)

    def imports(self, *roots: str) -> bool:
        """True when the file imports one of ``roots`` or anything beneath it."""
        for module in self.modules:
            for root in roots:
                if module == root or module.startswith((root + ".", root + "/", root + "::")):
                    return True
        return False

    def line_at(self, offset: int) -> int:
        return self.text.count("\n", 0, offset) + 1

    def finditer(self, pattern: re.Pattern[str]) -> Iterator[tuple[re.Match[str], int]]:
        for match in pattern.finditer(self.text):
            yield match, self.line_at(match.start())
