from __future__ import annotations

from collections.abc import Callable
from textwrap import dedent

import pytest

from codetour.parse import FileParse, Reference, RefKind, Symbol, parse_source
from codetour.scan.languages import Language

Parse = Callable[[str], FileParse]


@pytest.fixture
def py() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.PYTHON)


@pytest.fixture
def ts() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.TYPESCRIPT)


@pytest.fixture
def js() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.JAVASCRIPT)


def symbol(result: FileParse, qualified: str) -> Symbol:
    matches = [s for s in result.symbols if s.qualified_name == qualified]
    assert len(matches) == 1, f"{qualified!r} in {[s.qualified_name for s in result.symbols]}"
    return matches[0]


def refs(result: FileParse, kind: RefKind) -> list[Reference]:
    return [r for r in result.references if r.kind is kind]


@pytest.fixture
def java() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.JAVA)


@pytest.fixture
def go() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.GO)


@pytest.fixture
def rust() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.RUST)


@pytest.fixture
def csharp() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.CSHARP)


@pytest.fixture
def kotlin() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.KOTLIN)


@pytest.fixture
def php() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.PHP)


@pytest.fixture
def ruby() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.RUBY)


@pytest.fixture
def swift() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.SWIFT)


@pytest.fixture
def cpp() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.CPP)


@pytest.fixture
def scala() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.SCALA)


@pytest.fixture
def elixir() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.ELIXIR)


@pytest.fixture
def lua() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.LUA)


@pytest.fixture
def dart() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.DART)


@pytest.fixture
def zig() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.ZIG)


@pytest.fixture
def haskell() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.HASKELL)


@pytest.fixture
def julia() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.JULIA)


@pytest.fixture
def ocaml() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.OCAML)


@pytest.fixture
def perl() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.PERL)


@pytest.fixture
def bash() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.BASH)


@pytest.fixture
def fsharp() -> Parse:
    return lambda src: parse_source(dedent(src).encode(), Language.FSHARP)
