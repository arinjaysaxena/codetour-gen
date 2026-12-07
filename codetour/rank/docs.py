"""Mentions of code in the README and docs: what the authors themselves think matters."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable

from codetour.rank.exclude import stem


def count_mentions(
    docs: Iterable[str], paths: Iterable[str], symbol_names: Iterable[str]
) -> tuple[dict[str, int], dict[str, int]]:
    """Count mentions of files (by path, or by name when unambiguous) and of symbol names.

    Names shorter than 4 characters are ignored: ``run`` or ``db`` appear in any prose.
    Returns ``(by_path, by_symbol_name)``.
    """
    text = "\n".join(docs)
    path_list = sorted(set(paths))
    stems = Counter(stem(p) for p in path_list)
    by_path: dict[str, int] = {}
    for path in path_list:
        count = len(re.findall(re.escape(path), text))
        base = path.rsplit("/", 1)[-1]
        if count == 0 and stems[stem(path)] == 1 and len(base) >= 4:
            count = len(re.findall(rf"(?<![\w/.-]){re.escape(base)}\b", text))
        if count:
            by_path[path] = count
    by_symbol: dict[str, int] = {}
    for name in sorted(set(symbol_names)):
        if len(name) < 4:
            continue
        count = len(re.findall(rf"(?<![\w.]){re.escape(name)}(?!\w)", text))
        if count:
            by_symbol[name] = count
    return by_path, by_symbol
