"""The symbol table: every definition in the repository, addressable by file and name."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from codetour.parse.models import FileParse, Symbol


def symbol_id(path: str, qualified_name: str) -> str:
    """Stable identifier of a definition, e.g. ``app/db.py::OrderRepo.save``."""
    return f"{path}::{qualified_name}"


@dataclass(frozen=True)
class SymbolEntry:
    path: str
    symbol: Symbol

    @property
    def id(self) -> str:
        return symbol_id(self.path, self.symbol.qualified_name)


class SymbolTable:
    """Indexes definitions by file, by qualified name and by simple name."""

    def __init__(self, parses: Iterable[FileParse]) -> None:
        self._by_file: dict[str, tuple[Symbol, ...]] = {}
        self._by_id: dict[str, SymbolEntry] = {}
        self._by_name: dict[str, list[SymbolEntry]] = defaultdict(list)
        for parse in parses:
            self._by_file[parse.path] = parse.symbols
            for sym in parse.symbols:
                entry = SymbolEntry(parse.path, sym)
                self._by_id[entry.id] = entry
                self._by_name[sym.name].append(entry)

    def __len__(self) -> int:
        return len(self._by_id)

    def __iter__(self) -> Iterator[SymbolEntry]:
        return iter(self._by_id.values())

    def files(self) -> list[str]:
        return sorted(self._by_file)

    def in_file(self, path: str) -> tuple[Symbol, ...]:
        return self._by_file.get(path, ())

    def get(self, sid: str) -> SymbolEntry | None:
        return self._by_id.get(sid)

    def lookup(self, path: str, qualified_name: str) -> Symbol | None:
        entry = self._by_id.get(symbol_id(path, qualified_name))
        return entry.symbol if entry else None

    def top_level(self, path: str, name: str) -> Symbol | None:
        """A definition called ``name`` that is not nested inside another symbol."""
        for sym in self._by_file.get(path, ()):
            if sym.name == name and sym.parent is None:
                return sym
        return None

    def named(self, name: str) -> list[SymbolEntry]:
        return list(self._by_name.get(name, ()))
