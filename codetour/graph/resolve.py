"""Resolve every import reference of a repository to files and symbols."""

from __future__ import annotations

from collections.abc import Sequence

from codetour.graph._bash import resolve_bash
from codetour.graph._cpp import resolve_cpp
from codetour.graph._csharp import resolve_csharp
from codetour.graph._dart import resolve_dart
from codetour.graph._elixir import resolve_elixir
from codetour.graph._fsharp import resolve_fsharp
from codetour.graph._go import resolve_go
from codetour.graph._haskell import resolve_haskell
from codetour.graph._java import resolve_java
from codetour.graph._js import resolve_js
from codetour.graph._julia import resolve_julia
from codetour.graph._kotlin import resolve_kotlin
from codetour.graph._lua import resolve_lua
from codetour.graph._ocaml import resolve_ocaml
from codetour.graph._perl import resolve_perl
from codetour.graph._php import resolve_php
from codetour.graph._python import resolve_python
from codetour.graph._ruby import resolve_ruby
from codetour.graph._rust import resolve_rust
from codetour.graph._swift import resolve_swift
from codetour.graph._zig import resolve_zig
from codetour.graph.models import ResolvedImport
from codetour.graph.repo_index import RepoIndex
from codetour.graph.symbols import SymbolTable
from codetour.parse.models import FileParse, Reference, RefKind
from codetour.scan.languages import Language


def resolve_import(
    importer: FileParse,
    ref: Reference,
    index: RepoIndex,
    table: SymbolTable,
    parses: dict[str, FileParse],
) -> ResolvedImport:
    """Resolve one import reference using the rules of the importer's language."""
    match importer.language:
        case Language.TYPESCRIPT | Language.JAVASCRIPT:
            return resolve_js(importer, ref, index, table, parses)
        case Language.PYTHON:
            return resolve_python(importer, ref, index, table)
        case Language.JAVA:
            return resolve_java(importer, ref, index, table)
        case Language.GO:
            return resolve_go(importer, ref, index)
        case Language.RUST:
            return resolve_rust(importer, ref, index, table)
        case Language.CPP:
            return resolve_cpp(importer, ref, index)
        case Language.SWIFT:
            return resolve_swift(importer, ref, index)
        case Language.RUBY:
            return resolve_ruby(importer, ref, index)
        case Language.PHP:
            return resolve_php(importer, ref, index, table)
        case Language.KOTLIN:
            return resolve_kotlin(importer, ref, index, table)
        case Language.SCALA:
            # The parser keeps the package path apart from the imported name; the shared
            # resolver wants the full dotted path of a named import.
            if ref.name != "*":
                ref = ref.model_copy(update={"module": f"{ref.module}.{ref.name}"})
            return resolve_kotlin(importer, ref, index, table, ".scala")
        case Language.CSHARP:
            return resolve_csharp(importer, ref, index, table)
        case Language.ELIXIR:
            return resolve_elixir(importer, ref, index, table)
        case Language.DART:
            return resolve_dart(importer, ref, index)
        case Language.LUA:
            return resolve_lua(importer, ref, index)
        case Language.ZIG:
            return resolve_zig(importer, ref, index, table)
        case Language.HASKELL:
            return resolve_haskell(importer, ref, index, table)
        case Language.JULIA:
            return resolve_julia(importer, ref, index, table)
        case Language.OCAML:
            return resolve_ocaml(importer, ref, index, table)
        case Language.PERL:
            return resolve_perl(importer, ref, index, table)
        case Language.BASH:
            return resolve_bash(importer, ref, index)
        case Language.FSHARP:
            return resolve_fsharp(importer, ref, index, table, parses)


def resolve_imports(
    parses: Sequence[FileParse], index: RepoIndex, table: SymbolTable
) -> list[ResolvedImport]:
    """Resolve all imports, in file order then source order, so the result is deterministic."""
    by_path = {p.path: p for p in parses}
    out: list[ResolvedImport] = []
    for parse in sorted(parses, key=lambda p: p.path):
        out.extend(
            resolve_import(parse, ref, index, table, by_path)
            for ref in parse.references
            if ref.kind is RefKind.IMPORT
        )
    return out
