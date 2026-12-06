from __future__ import annotations

from pathlib import Path

from codetour.parse import (
    FileParse,
    SymbolKind,
    content_hash,
    parse_cached,
    parse_file,
    parse_source,
)
from codetour.scan.cache import ParseCache
from codetour.scan.languages import Language

SRC = b"class A:\n    def m(self):\n        return helper()\n"


def test_parse_is_deterministic_and_hashes_content() -> None:
    first = parse_source(SRC, Language.PYTHON, "a.py")
    second = parse_source(SRC, Language.PYTHON, "a.py")
    assert first == second
    assert first.content_hash == content_hash(SRC)


def test_empty_file_parses_to_nothing() -> None:
    result = parse_source(b"", Language.PYTHON, "empty.py")
    assert result.symbols == ()
    assert result.references == ()
    assert not result.has_syntax_errors


def test_file_parse_round_trips_through_json() -> None:
    result = parse_source(SRC, Language.PYTHON, "a.py")
    assert FileParse.model_validate_json(result.model_dump_json()) == result


def test_cache_hit_reuses_entry_for_identical_content_at_a_new_path(tmp_path: Path) -> None:
    cache = ParseCache(tmp_path, "parse-v1")
    first = parse_cached(cache, "pkg/a.py", SRC, Language.PYTHON)
    second = parse_cached(cache, "copy/b.py", SRC, Language.PYTHON)
    assert (cache.misses, cache.hits) == (1, 1)
    assert second.path == "copy/b.py"
    assert second.symbols == first.symbols


def test_tsx_and_ts_do_not_share_cache_entries(tmp_path: Path) -> None:
    cache = ParseCache(tmp_path, "parse-v1")
    source = b"const x = 1;\n"
    parse_cached(cache, "a.ts", source, Language.TYPESCRIPT)
    parse_cached(cache, "a.tsx", source, Language.TYPESCRIPT)
    assert cache.hits == 0


def test_nested_symbol_spans_nest_correctly() -> None:
    result = parse_file("a.py", SRC, Language.PYTHON)
    cls, method = result.symbols
    assert cls.kind is SymbolKind.CLASS
    assert method.kind is SymbolKind.METHOD
    assert cls.start_line <= method.start_line <= method.end_line <= cls.end_line
