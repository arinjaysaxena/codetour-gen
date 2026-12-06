"""Symbol table and cross-file resolution."""

from codetour.graph.build import CodeGraph, EdgeKind, Unresolved, build_graph
from codetour.graph.models import Confidence, ResolvedImport, ResolveStatus
from codetour.graph.repo_index import RepoIndex
from codetour.graph.resolve import resolve_import, resolve_imports
from codetour.graph.symbols import SymbolEntry, SymbolTable, symbol_id

__all__ = [
    "CodeGraph",
    "Confidence",
    "EdgeKind",
    "RepoIndex",
    "ResolveStatus",
    "ResolvedImport",
    "SymbolEntry",
    "SymbolTable",
    "Unresolved",
    "build_graph",
    "resolve_import",
    "resolve_imports",
    "symbol_id",
]
