"""Find identifiers in prose and check them against what the repository really defines."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from codetour.graph.symbols import SymbolTable

_BACKTICKED = re.compile(r"`([^`\n]+)`")
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Words in running text that are plainly code: snake_case, camelCase/PascalCase, name(), a.b.c
_CODE_WORD = re.compile(
    r"\b(?:[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+|[a-z]+[A-Z][A-Za-z0-9]*|[A-Z][a-z0-9]+[A-Z][A-Za-z0-9]*"
    r"|[A-Za-z_][A-Za-z0-9_]*\(\)|[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)"
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def identifiers_in(text: str) -> set[str]:
    """Identifiers the text presents as code: backticked spans plus unmistakable code words."""
    found: set[str] = set()
    for span in _BACKTICKED.findall(text):
        found.update(_TOKEN.findall(span))
    stripped = _BACKTICKED.sub(" ", text)
    for word in _CODE_WORD.findall(stripped):
        found.update(_TOKEN.findall(word))
    return found


def split_sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_END.split(text.strip()) if s]


def vocabulary(
    table: SymbolTable, paths: Iterable[str] = (), extra_text: str = ""
) -> frozenset[str]:
    """Everything a narration may legitimately name: symbols, their parts, files and local code."""
    words: set[str] = set()
    for entry in table:
        words.add(entry.symbol.name)
        words.update(_TOKEN.findall(entry.symbol.qualified_name))
        if entry.symbol.parent:
            words.update(_TOKEN.findall(entry.symbol.parent))
    for path in {*paths, *table.files()}:
        words.update(_TOKEN.findall(path))
    words.update(_TOKEN.findall(extra_text))
    return frozenset(words)


@dataclass(frozen=True)
class Checked:
    """Prose with every sentence that names an unknown identifier removed."""

    sentences: tuple[str, ...]
    removed: tuple[str, ...]  # the invented identifiers, sorted


def check_sentences(sentences: Iterable[str], known: frozenset[str]) -> Checked:
    kept: list[str] = []
    bad: set[str] = set()
    for sentence in sentences:
        unknown = {i for i in identifiers_in(sentence) if i not in known}
        if unknown:
            bad |= unknown
        else:
            kept.append(sentence)
    return Checked(tuple(kept), tuple(sorted(bad)))
