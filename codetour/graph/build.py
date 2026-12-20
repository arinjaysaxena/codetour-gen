"""Build the dependency graph: imports, calls, inheritance and instantiation, with confidence.

Resolution is deliberately conservative. A link is only ``high`` confidence when the code itself
names its target (a local definition, an imported symbol, ``self.method``, ``module.function``).
Receiver types are not inferred, so a call on an unknown variable is matched by method name within
progressively wider scopes and capped at ``medium``/``low``. Ambiguous matches are never guessed:
they are reported in ``CodeGraph.unresolved`` instead of becoming edges.
"""

from __future__ import annotations

import posixpath
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

import networkx as nx

from codetour.graph.models import Confidence, ResolvedImport, ResolveStatus
from codetour.graph.repo_index import RepoIndex
from codetour.graph.resolve import resolve_imports
from codetour.graph.symbols import SymbolEntry, SymbolTable, symbol_id
from codetour.parse.models import FileParse, Reference, RefKind, Symbol, SymbolKind
from codetour.scan.languages import Language

CLASS_LIKE = frozenset(
    {
        SymbolKind.CLASS,
        SymbolKind.INTERFACE,
        SymbolKind.ENUM,
        SymbolKind.STRUCT,
        SymbolKind.TRAIT,
        SymbolKind.TYPE_ALIAS,
    }
)
_IMPLICIT_SELF = frozenset(
    {
        Language.SWIFT,
        Language.CPP,
        Language.SCALA,
        Language.ELIXIR,
        Language.DART,
        Language.PERL,
    }
)
_UNQUALIFIED_IMPORTS = frozenset(
    {
        Language.HASKELL,
        Language.JULIA,
        Language.OCAML,
        Language.PERL,
        Language.BASH,
        Language.FSHARP,
    }
)
SELF_NAMES = frozenset({"self", "this", "cls", "super"})
_SEGMENT = re.compile(r"::|\.")
_MAX_MRO = 8
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")


def _tokens(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def _is_subsequence(short: str, long: str) -> bool:
    it = iter(long)
    return all(ch in it for ch in short)


def name_affinity(receiver: str, owner: str) -> bool:
    """Whether a variable name plausibly holds an instance of class ``owner``.

    ``service`` ~ ``OrderService``, ``repo`` ~ ``OrderRepository``, ``db`` ~ ``Database`` and
    ``svc`` ~ ``Service`` match; ``app`` ~ ``OrderRepo`` does not.
    """
    last = _segments(receiver)[-1] if _segments(receiver) else receiver
    wanted = _tokens(last)
    owned = _tokens(owner)
    for word in wanted:
        for cls in owned:
            if cls.startswith(word) or (len(cls) >= 3 and word.startswith(cls)):
                return True
            if word[0] == cls[0] and len(word) >= 2 and _is_subsequence(word, cls):
                return True
    return False


class EdgeKind(StrEnum):
    IMPORT = "import"
    CALL = "call"
    EXTENDS = "extends"
    IMPLEMENTS = "implements"
    INSTANTIATE = "instantiate"


_REF_TO_EDGE = {
    RefKind.CALL: EdgeKind.CALL,
    RefKind.EXTENDS: EdgeKind.EXTENDS,
    RefKind.IMPLEMENTS: EdgeKind.IMPLEMENTS,
    RefKind.INSTANTIATE: EdgeKind.INSTANTIATE,
}
_CONFIDENCE_RANK = {Confidence.LOW: 0, Confidence.MEDIUM: 1, Confidence.HIGH: 2}


@dataclass(frozen=True)
class Unresolved:
    """A reference that could not be tied to exactly one definition."""

    path: str
    reference: Reference
    reason: str


@dataclass(frozen=True)
class Binding:
    """What a name introduced by an import stands for inside one file."""

    kind: str  # "symbol" | "module" | "value" | "external"
    files: tuple[str, ...] = ()
    symbol: str | None = None
    confidence: Confidence = Confidence.HIGH


@dataclass(frozen=True)
class Target:
    path: str
    qualified: str
    confidence: Confidence


class CodeGraph:
    """A multigraph over files and symbols plus the references that stayed unresolved.

    Node ids are file paths (``kind="file"``) and ``path::Qualified.name`` (``kind="symbol"``).
    Edge attributes: ``kind`` (:class:`EdgeKind`), ``confidence``, ``line``.
    """

    def __init__(
        self,
        graph: nx.MultiDiGraph[str],
        table: SymbolTable,
        imports: list[ResolvedImport],
        unresolved: list[Unresolved],
    ) -> None:
        self.graph = graph
        self.table = table
        self.imports = imports
        self.unresolved = unresolved

    def edges(
        self, kind: EdgeKind | None = None, min_confidence: Confidence = Confidence.LOW
    ) -> list[tuple[str, str, EdgeKind, Confidence, int]]:
        floor = _CONFIDENCE_RANK[min_confidence]
        out: list[tuple[str, str, EdgeKind, Confidence, int]] = []
        for src, dst, data in self.graph.edges(data=True):
            if kind is not None and data["kind"] is not kind:
                continue
            if _CONFIDENCE_RANK[data["confidence"]] < floor:
                continue
            out.append((src, dst, data["kind"], data["confidence"], data["line"]))
        return sorted(out, key=lambda e: (e[0], e[1], e[4], e[2]))

    def callees(self, node: str, min_confidence: Confidence = Confidence.MEDIUM) -> list[str]:
        return sorted(
            {d for s, d, k, _, _ in self.edges(EdgeKind.CALL, min_confidence) if s == node}
        )

    def callers(self, node: str, min_confidence: Confidence = Confidence.MEDIUM) -> list[str]:
        return sorted(
            {s for s, d, k, _, _ in self.edges(EdgeKind.CALL, min_confidence) if d == node}
        )

    def file_graph(self, min_confidence: Confidence = Confidence.MEDIUM) -> nx.DiGraph[str]:
        """Files as nodes; edge ``a -> b`` is weighted by the links from ``a`` into ``b``."""
        out: nx.DiGraph[str] = nx.DiGraph()
        out.add_nodes_from(self.table.files())
        for src, dst, _, _, _ in self.edges(min_confidence=min_confidence):
            a, b = _file_of(src), _file_of(dst)
            if a == b:
                continue
            weight = out.get_edge_data(a, b, {"weight": 0})["weight"] + 1
            out.add_edge(a, b, weight=weight)
        return out


def _file_of(node_id: str) -> str:
    return node_id.split("::", 1)[0]


def _first_segment(text: str) -> str:
    return _SEGMENT.split(text.strip(), maxsplit=1)[0]


def _segments(text: str) -> list[str]:
    return [s for s in _SEGMENT.split(text.strip()) if s]


def _bindings(imports: Iterable[ResolvedImport]) -> dict[str, Binding]:
    out: dict[str, Binding] = {}
    for imp in imports:
        key = _binding_key(imp)
        if key is None:
            continue
        if imp.status is not ResolveStatus.RESOLVED:
            out[key] = Binding("external")
        elif imp.is_module:
            out[key] = Binding("module", imp.targets, confidence=imp.confidence)
        elif imp.symbol is not None:
            out[key] = Binding("symbol", imp.targets, imp.symbol, imp.confidence)
        else:
            out[key] = Binding("value", imp.targets, confidence=imp.confidence)
    return out


def _binding_key(imp: ResolvedImport) -> str | None:
    ref = imp.reference
    if ref.alias in (".", "_", "*"):
        return None
    if ref.alias:
        return ref.alias
    if ref.name in ("*", "default") or ref.module is None:
        return None if ref.name in ("*", "default") else ref.name
    if ref.name == ref.module:  # Go / Rust modules / `import a.b`
        return _SEGMENT.split(ref.name.replace("/", "."))[-1] if "/" in ref.name else ref.name
    return ref.name


class _Resolver:
    def __init__(
        self, parses: Sequence[FileParse], table: SymbolTable, imports: list[ResolvedImport]
    ) -> None:
        self.table = table
        self.by_path = {p.path: p for p in parses}
        self.imports_by_file: dict[str, list[ResolvedImport]] = defaultdict(list)
        for imp in imports:
            self.imports_by_file[imp.importer].append(imp)
        self.bindings = {path: _bindings(imps) for path, imps in self.imports_by_file.items()}
        self.bases: dict[str, list[str]] = defaultdict(list)  # class id -> base class ids

    # -- scopes ------------------------------------------------------------------------------

    def imported_files(self, path: str) -> list[str]:
        files = {t for imp in self.imports_by_file.get(path, ()) for t in imp.targets}
        return sorted(files - {path})

    def unqualified_import(self, path: str, name: str, *, class_only: bool) -> Target | None:
        """A name that exactly one unqualified whole-module import brings into scope.

        Haskell imports everything a module exports unless the import is ``qualified``; such an
        import has no alias, and the name is bound only if one imported module declares it.
        """
        files = sorted(
            {
                t
                for imp in self.imports_by_file.get(path, ())
                if imp.status is ResolveStatus.RESOLVED
                and imp.reference.alias is None
                and imp.reference.name == imp.reference.module
                for t in imp.targets
                if t != path
            }
        )
        # A Perl module exports the subs of its package, which are the methods of its class.
        perl = self.by_path[path].language is Language.PERL
        found = [
            e
            for e in self._matching(files, name, methods=perl)
            if (e.symbol.parent is None or (perl and "." not in e.symbol.parent))
            and (not class_only or e.symbol.kind in CLASS_LIKE)
        ]
        if len(found) != 1:
            return None
        return Target(found[0].path, found[0].symbol.qualified_name, Confidence.MEDIUM)

    def own_package(self, path: str, name: str) -> Symbol | None:
        """The class of a Perl package this file declares, named in full (``Shop::Order``)."""
        if "::" not in name or self.by_path[path].language is not Language.PERL:
            return None
        found = self.table.top_level(path, name.rsplit("::", 1)[-1])
        return found if found is not None and found.kind in CLASS_LIKE else None

    def sibling_files(self, path: str) -> list[str]:
        """Files whose names are in scope without an import: those of the same directory, or,
        for F#, those that declare the same namespace (or the one around a ``module A.B``)."""
        if self.by_path[path].language is Language.FSHARP:
            spaces = {d.rpartition(".")[0] for d in self.by_path[path].declares}
            spaces |= set(self.by_path[path].declares)
            spaces.discard("")
            return [
                p
                for p in self.table.files()
                if p != path and spaces & set(self.by_path[p].declares)
            ]
        directory = posixpath.dirname(path)
        return [p for p in self.table.files() if p != path and posixpath.dirname(p) == directory]

    def _matching(self, files: Iterable[str], name: str, *, methods: bool) -> list[SymbolEntry]:
        out: list[SymbolEntry] = []
        for path in files:
            for sym in self.table.in_file(path):
                if sym.name != name:
                    continue
                is_method = sym.kind is SymbolKind.METHOD
                if methods == is_method or (methods and sym.kind is SymbolKind.FUNCTION):
                    out.append(SymbolEntry(path, sym))
        return out

    def by_name_in_scopes(
        self,
        path: str,
        name: str,
        *,
        methods: bool,
        receiver: str | None = None,
        exclude: str | None = None,
        cap: Confidence | None = None,
    ) -> tuple[Target | None, str | None]:
        """Unique definition of ``name`` in the nearest scope that has one."""
        scopes = (
            ([path], Confidence.MEDIUM),
            (self.imported_files(path), Confidence.MEDIUM),
            (self.sibling_files(path), Confidence.MEDIUM),
            (self.table.files(), Confidence.LOW),
        )
        for files, confidence in scopes:
            found = [e for e in self._matching(files, name, methods=methods) if e.id != exclude]
            if len(found) == 1:
                only = found[0]
                if cap is not None:
                    confidence = min(confidence, cap, key=_CONFIDENCE_RANK.__getitem__)
                if receiver is not None and only.symbol.parent is not None:
                    owner = only.symbol.parent.rsplit(".", 1)[-1]
                    if not name_affinity(receiver, owner):
                        confidence = Confidence.LOW
                return Target(only.path, only.symbol.qualified_name, confidence), None
            if len(found) > 1:
                return None, f"{len(found)} definitions named {name!r} are equally close"
        return None, f"no definition of {name!r}"

    # -- name lookups ------------------------------------------------------------------------

    def class_members(self, class_id: str, name: str, depth: int = 0) -> Target | None:
        path, _, qualified = class_id.partition("::")
        direct = self.table.lookup(path, f"{qualified}.{name}")
        if direct is not None:
            return Target(path, direct.qualified_name, Confidence.HIGH)
        if depth >= _MAX_MRO:
            return None
        for base in self.bases.get(class_id, ()):
            inherited = self.class_members(base, name, depth + 1)
            if inherited is not None:
                return Target(inherited.path, inherited.qualified, Confidence.MEDIUM)
        return None

    def implicit_self(self, path: str, ref: Reference) -> Target | None:
        """A bare call inside a type that names one of its (or its bases') members.

        Swift, C++, Scala and Elixir (a module's own functions) let ``self``/``this`` be omitted,
        so ``validate(order)`` in a method is ``self.validate``.
        """
        owner = self.owner_class(path, self.enclosing_symbol(path, ref))
        if owner is None:
            return None
        return self.class_members(symbol_id(path, owner), ref.name)

    def plain_name(
        self, path: str, ref: Reference, *, class_only: bool
    ) -> tuple[Target | None, str | None]:
        """Resolve a bare name: local, imported, same package, then repo-wide unique."""
        name = ref.name.rsplit(".", 1)[-1] if class_only else ref.name
        local = self.table.top_level(path, name) or self.own_package(path, name)
        if local is not None and (not class_only or local.kind in CLASS_LIKE):
            return Target(path, local.qualified_name, Confidence.HIGH), None
        binding = self.bindings.get(path, {}).get(name)
        if binding is not None:
            if binding.kind == "symbol" and binding.symbol is not None:
                return Target(binding.files[0], binding.symbol, binding.confidence), None
            if binding.kind == "external":
                return None, None
            if binding.kind == "value":
                return None, f"{name!r} is imported but not defined as a symbol"
        language = self.by_path[path].language
        if language in _UNQUALIFIED_IMPORTS:
            # modules in one directory do not see each other without an import
            offered = self.unqualified_import(path, name, class_only=class_only)
            if offered is not None:
                return offered, None
        if language is Language.FSHARP or language not in _UNQUALIFIED_IMPORTS:
            for sibling in self.sibling_files(path):
                sym = self.table.top_level(sibling, name)
                if sym is not None and (not class_only or sym.kind in CLASS_LIKE):
                    return Target(sibling, sym.qualified_name, Confidence.MEDIUM), None
        wanted = [e for e in self.table.named(name) if e.symbol.parent is None]
        if class_only:
            wanted = [e for e in wanted if e.symbol.kind in CLASS_LIKE]
        else:
            wanted = [
                e
                for e in wanted
                if e.symbol.kind in CLASS_LIKE or e.symbol.kind is SymbolKind.FUNCTION
            ]
        if len(wanted) == 1:
            return Target(wanted[0].path, wanted[0].symbol.qualified_name, Confidence.LOW), None
        if len(wanted) > 1:
            return None, f"{len(wanted)} definitions named {name!r} in the repository"
        return None, f"no definition of {name!r}"

    def with_receiver(self, path: str, ref: Reference) -> tuple[Target | None, str | None]:
        assert ref.receiver is not None
        receiver = ref.receiver
        segments = _segments(receiver)
        head = segments[0] if segments else receiver
        enclosing = self.enclosing_symbol(path, ref)
        caller = symbol_id(path, enclosing.qualified_name) if enclosing else None

        if head in SELF_NAMES:
            owner = self.owner_class(path, enclosing)
            if len(segments) == 1 and owner is not None:
                found = self.class_members(symbol_id(path, owner), ref.name)
                if found is not None:
                    return found, None
            if len(segments) == 1:  # `self.m()` that no class in sight defines: dynamic or mixin
                return self.by_name_in_scopes(
                    path, ref.name, methods=True, exclude=caller, cap=Confidence.LOW
                )
            return self.by_name_in_scopes(
                path, ref.name, methods=True, receiver=receiver, exclude=caller
            )

        bindings = self.bindings.get(path, {})
        binding = bindings.get(receiver) or bindings.get(head)
        if binding is not None:
            whole = bindings.get(receiver) is binding and len(segments) > 1
            return self.through_binding(path, ref, binding, segments, caller, whole=whole)
        if "(" in receiver or ")" in receiver:
            return None, "receiver is a call chain"
        local_class = self.table.top_level(path, head)
        if local_class is None and len(segments) > 1:
            local_class = self.own_package(path, receiver)
            segments = segments[-1:]
        if local_class is not None and local_class.kind in CLASS_LIKE and len(segments) == 1:
            found = self.class_members(symbol_id(path, local_class.qualified_name), ref.name)
            if found is not None:
                return found, None
        return self.by_name_in_scopes(
            path, ref.name, methods=True, receiver=receiver, exclude=caller
        )

    def through_binding(
        self,
        path: str,
        ref: Reference,
        binding: Binding,
        segments: list[str],
        caller: str | None,
        *,
        whole: bool = False,
    ) -> tuple[Target | None, str | None]:
        """``whole``: the receiver is the full name that was imported (``Shop::Order``)."""
        if binding.kind == "external":
            return None, None
        if binding.kind == "module":
            rest = segments[1:]
            for file in binding.files:
                if not rest:
                    sym = self.table.top_level(file, ref.name)
                    if sym is not None:
                        return Target(file, sym.qualified_name, binding.confidence), None
                else:
                    cls = self.table.top_level(file, rest[0])
                    if cls is not None and len(rest) == 1:
                        member = self.class_members(symbol_id(file, cls.qualified_name), ref.name)
                        if member is not None:
                            return member, None
                        return Target(file, cls.qualified_name, Confidence.MEDIUM), None
            return None, f"{ref.name!r} not found in module {segments[0]!r}"
        if (
            binding.kind == "symbol"
            and binding.symbol is not None
            and (len(segments) == 1 or whole)
        ):
            owner_id = symbol_id(binding.files[0], binding.symbol)
            sym = self.table.lookup(binding.files[0], binding.symbol)
            if sym is not None and sym.kind in CLASS_LIKE:
                member = self.class_members(owner_id, ref.name)
                if member is not None:
                    return member, None
                return None, f"{binding.symbol}.{ref.name} is not defined"
        # an imported value (instance, function result): search the module it came from
        found = [e for e in self._matching(binding.files, ref.name, methods=True) if e.id != caller]
        if len(found) == 1:
            return Target(found[0].path, found[0].symbol.qualified_name, Confidence.MEDIUM), None
        return self.by_name_in_scopes(
            path, ref.name, methods=True, receiver=ref.receiver, exclude=caller
        )

    # -- helpers -----------------------------------------------------------------------------

    def enclosing_symbol(self, path: str, ref: Reference) -> Symbol | None:
        return self.table.lookup(path, ref.enclosing) if ref.enclosing else None

    def owner_class(self, path: str, enclosing: Symbol | None) -> str | None:
        cur = enclosing
        while cur is not None:
            if cur.kind in CLASS_LIKE:
                return cur.qualified_name
            cur = self.table.lookup(path, cur.parent) if cur.parent else None
        return None


def build_graph(
    parses: Sequence[FileParse], index: RepoIndex, table: SymbolTable | None = None
) -> CodeGraph:
    """Resolve imports, then inheritance, then calls and instantiations, into one graph."""
    table = table or SymbolTable(parses)
    imports = resolve_imports(parses, index, table)
    resolver = _Resolver(parses, table, imports)
    graph: nx.MultiDiGraph[str] = nx.MultiDiGraph()
    for path in table.files():
        graph.add_node(path, kind="file", path=path)
    for entry in table:
        graph.add_node(
            entry.id,
            kind="symbol",
            path=entry.path,
            name=entry.symbol.name,
            symbol_kind=entry.symbol.kind,
            start_line=entry.symbol.start_line,
            end_line=entry.symbol.end_line,
        )
    unresolved: list[Unresolved] = []

    def add(src: str, dst: str, kind: EdgeKind, confidence: Confidence, line: int) -> None:
        graph.add_edge(src, dst, kind=kind, confidence=confidence, line=line)

    for imp in imports:
        if imp.status is ResolveStatus.UNRESOLVED:
            unresolved.append(
                Unresolved(imp.importer, imp.reference, imp.note or "unresolved import")
            )
        if imp.status is not ResolveStatus.RESOLVED:
            continue
        for imported in imp.targets:
            dst = imported
            if imp.symbol and table.get(symbol_id(imported, imp.symbol)):
                dst = symbol_id(imported, imp.symbol)
            add(imp.importer, dst, EdgeKind.IMPORT, imp.confidence, imp.reference.line)

    ordered = sorted(parses, key=lambda p: p.path)

    def node_for(path: str, ref: Reference) -> str:
        if ref.enclosing and table.lookup(path, ref.enclosing) is not None:
            return symbol_id(path, ref.enclosing)
        return path

    # inheritance first: method lookup through base classes needs it
    for parse in ordered:
        for ref in parse.references:
            if ref.kind not in (RefKind.EXTENDS, RefKind.IMPLEMENTS):
                continue
            target, reason = resolver.plain_name(parse.path, ref, class_only=True)
            if target is None:
                if reason:
                    unresolved.append(Unresolved(parse.path, ref, reason))
                continue
            src = node_for(parse.path, ref)
            dst = symbol_id(target.path, target.qualified)
            resolver.bases[src].append(dst)
            add(src, dst, _REF_TO_EDGE[ref.kind], target.confidence, ref.line)

    for parse in ordered:
        for ref in parse.references:
            if ref.kind not in (RefKind.CALL, RefKind.INSTANTIATE):
                continue
            if ref.receiver is None:
                target, reason = None, None
                if ref.kind is RefKind.CALL and parse.language in _IMPLICIT_SELF:
                    target = resolver.implicit_self(parse.path, ref)
                if target is None:
                    target, reason = resolver.plain_name(parse.path, ref, class_only=False)
            else:
                target, reason = resolver.with_receiver(parse.path, ref)
            if target is None:
                if reason:
                    unresolved.append(Unresolved(parse.path, ref, reason))
                continue
            symbol = table.lookup(target.path, target.qualified)
            kind = _REF_TO_EDGE[ref.kind]
            if symbol is not None and symbol.kind in CLASS_LIKE:
                kind = EdgeKind.INSTANTIATE
            add(
                node_for(parse.path, ref),
                symbol_id(target.path, target.qualified),
                kind,
                target.confidence,
                ref.line,
            )

    return CodeGraph(graph, table, imports, unresolved)
