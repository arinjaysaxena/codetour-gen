from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from textwrap import dedent

import pytest

from codetour.graph import RepoIndex, ResolvedImport, SymbolTable, resolve_imports
from codetour.parse import FileParse, parse_source
from codetour.scan.languages import detect_language


@dataclass
class Repo:
    parses: list[FileParse]
    index: RepoIndex
    table: SymbolTable
    imports: list[ResolvedImport]

    def of(self, importer: str, name: str, module: str | None = None) -> ResolvedImport:
        found = [
            r
            for r in self.imports
            if r.importer == importer
            and r.reference.name == name
            and (module is None or r.reference.module == module)
        ]
        seen = [
            (r.reference.name, r.reference.module) for r in self.imports if r.importer == importer
        ]
        assert len(found) == 1, f"{importer} {name!r}: {seen}"
        return found[0]


MakeRepo = Callable[..., Repo]


@pytest.fixture
def make_repo() -> MakeRepo:
    def build(files: Mapping[str, str], configs: Mapping[str, str] | None = None) -> Repo:
        parses: list[FileParse] = []
        for path, source in files.items():
            language = detect_language(path)
            assert language is not None, path
            result = parse_source(dedent(source).encode(), language)
            parses.append(result.model_copy(update={"path": path}))
        index = RepoIndex([p.path for p in parses], configs)
        table = SymbolTable(parses)
        return Repo(parses, index, table, resolve_imports(parses, index, table))

    return build
