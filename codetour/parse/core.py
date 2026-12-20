"""Run per-language tree-sitter queries and turn the captures into symbols and references.

Each language ships a ``queries/<language>.scm`` file. The capture vocabulary is shared:

``@definition.<kind>``   the node of a definition; needs a ``@name`` capture in the same match
``@scope.<kind>``        a container that qualifies names inside it but is not itself a symbol
                         (for example a Rust ``impl`` block); needs ``@name``
``@receiver``            optional: for Go methods the receiver type that owns the method
``@reference.<kind>``    a use of a name; needs ``@name`` unless it is a bare module import
``@module`` ``@alias`` ``@receiver`` ``@default`` ``@namespace``
                         optional extras on references (see :func:`_build_reference`)

Anything the grammar cannot parse is reported through ``has_syntax_errors`` instead of
raising: tree-sitter always yields a tree, and a partially broken file is still worth touring.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from importlib import resources

from tree_sitter import Language as TSLanguage
from tree_sitter import Node, Parser, Query, QueryCursor

from codetour.parse.models import FileParse, Reference, RefKind, Symbol, SymbolKind
from codetour.scan.cache import ParseCache
from codetour.scan.languages import Language

_MAX_SIGNATURE = 200
_MAX_RECEIVER = 80
_CONTAINER_KINDS = frozenset(
    {SymbolKind.CLASS, SymbolKind.INTERFACE, SymbolKind.ENUM, SymbolKind.STRUCT, SymbolKind.TRAIT}
)
_WS = re.compile(r"\s+")
_OPEN_PAREN_SPACE = re.compile(r"\(\s+")
_CLOSE_PAREN_SPACE = re.compile(r",?\s+\)")
_LEADING_ATTRIBUTES = re.compile(r"^(?:(?:#\[|\[)[^\]]*\]\s*)+")

CACHE_NAMESPACE = "parse-v1"


class UnsupportedLanguageError(ValueError):
    """Raised when asked to parse a language that has no grammar bundled."""


@dataclass(frozen=True)
class LanguageSpec:
    """Everything language-specific that queries alone cannot express."""

    query_file: str
    decorators: Callable[[Node], tuple[str, ...]]
    exported: Callable[[Node, str], bool]
    outer: Callable[[Node], Node]
    """The node whose byte range delimits the symbol for containment (e.g. including decorators)."""
    module_text: Callable[[Node], str] | None = None
    """Rebuild the module path from a ``@module`` node when it is not one contiguous name."""
    capture_text: Callable[[Node], str] | None = None
    """Spell a ``@name`` or ``@receiver`` node when its source text is not the name to use."""
    skip_reference: Callable[[Node], bool] | None = None
    """True for a reference match that is really part of a definition's header."""
    merge_clauses: bool = False
    """Fold definitions with one qualified name (function clauses) into the first one."""
    tail: Callable[[Node], Node | None] | None = None
    """The node that ends a definition whose body is a sibling of its header (Dart methods)."""
    receiver_text: Callable[[Node], str] | None = None
    """Spell a reference's ``@receiver`` node; ``capture_text`` is used when this is not set."""
    expand: Callable[[Reference], tuple[Reference, ...]] | None = None
    """Split one reference into several (Perl ``use parent qw(A B)`` names two classes)."""
    declares: Callable[[Node], tuple[str, ...]] | None = None
    """The namespaces and modules a whole file declares, read from the root (F# ``namespace``)."""


def _text(node: Node) -> str:
    return (node.text or b"").decode("utf-8", errors="replace")


def _spelled(node: Node, spec: LanguageSpec) -> str:
    return spec.capture_text(node) if spec.capture_text is not None else _text(node)


def _collapse(text: str, limit: int = _MAX_SIGNATURE) -> str:
    text = _WS.sub(" ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _signature(node: Node, source: bytes) -> str:
    """The definition header: everything before the body, or the first line when there is none."""
    body = node.child_by_field_name("body")
    if body is not None and body.start_byte > node.start_byte:
        raw = source[node.start_byte : body.start_byte].decode("utf-8", errors="replace")
    else:
        lines = (
            source[node.start_byte : node.end_byte].decode("utf-8", errors="replace").split("\n")
        )
        # Annotations on their own lines are not part of the header.
        unannotated = [ln for ln in lines if not ln.lstrip().startswith("@")] or lines
        raw = unannotated[0]
    header = _collapse(_LEADING_ATTRIBUTES.sub("", raw).rstrip().rstrip("{:").rstrip())
    header = _OPEN_PAREN_SPACE.sub("(", header)
    return _CLOSE_PAREN_SPACE.sub(")", header)


@cache
def _spec(language: Language) -> LanguageSpec:
    from codetour.parse import langs  # local import: langs imports this module's helpers

    try:
        return langs.SPECS[language]
    except KeyError:  # pragma: no cover - every Language member has a spec
        raise UnsupportedLanguageError(str(language)) from None


@cache
def _grammar(language: Language, tsx: bool) -> TSLanguage:
    from codetour.parse import langs

    return TSLanguage(langs.grammar_pointer(language, tsx=tsx))


@cache
def _query(language: Language, tsx: bool) -> Query:
    spec = _spec(language)
    source = (
        resources.files("codetour.parse").joinpath("queries", spec.query_file).read_text("utf-8")
    )
    return Query(_grammar(language, tsx), source)


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class _RawSymbol:
    node: Node
    outer: Node
    end_byte: int
    end_row: int
    end_column: int
    name: str
    kind: SymbolKind | None  # None for scopes
    receiver: str | None


def parse_source(
    data: bytes, language: Language, path: str = "<memory>", *, tsx: bool = False
) -> FileParse:
    """Parse one file's bytes. ``tsx`` selects the TSX grammar for TypeScript sources."""
    spec = _spec(language)
    tsx = tsx and language is Language.TYPESCRIPT
    parser = Parser(_grammar(language, tsx))
    tree = parser.parse(data)
    query = _query(language, tsx)

    raws: list[_RawSymbol] = []
    ref_matches: list[dict[str, list[Node]]] = []
    ref_kinds: list[RefKind] = []
    seen_defs: set[tuple[int, int, str]] = set()

    for _, captures in QueryCursor(query).matches(tree.root_node):
        for capture_name, nodes in captures.items():
            category, _, kind_name = capture_name.partition(".")
            if category == "reference" and kind_name:
                if spec.skip_reference is not None and nodes and spec.skip_reference(nodes[0]):
                    break
                ref_matches.append(captures)
                ref_kinds.append(RefKind(kind_name))
                break
            if category in ("definition", "scope") and kind_name:
                name_nodes = captures.get("name")
                if not name_nodes or not nodes:
                    break
                node = nodes[0]
                name = _spelled(name_nodes[0], spec)
                key = (node.start_byte, node.end_byte, name)
                if key in seen_defs:
                    break
                seen_defs.add(key)
                receiver = captures.get("receiver")
                outer = spec.outer(node)
                tail = spec.tail(node) if spec.tail is not None else None
                end = tail if tail is not None else node
                raws.append(
                    _RawSymbol(
                        node=node,
                        outer=outer,
                        end_byte=max(outer.end_byte, end.end_byte),
                        end_row=end.end_point.row,
                        end_column=end.end_point.column,
                        name=name,
                        kind=SymbolKind(kind_name) if category == "definition" else None,
                        receiver=_spelled(receiver[0], spec) if receiver else None,
                    )
                )
                break

    symbols, owners = _assemble_symbols(raws, data, spec)
    references = _assemble_references(ref_matches, ref_kinds, owners, spec)
    return FileParse(
        path=path,
        language=language,
        content_hash=content_hash(data),
        symbols=tuple(symbols),
        references=tuple(references),
        declares=spec.declares(tree.root_node) if spec.declares is not None else (),
        has_syntax_errors=tree.root_node.has_error,
    )


def _end_line(row: int, column: int, start_row: int) -> int:
    """1-based last line; an indentation-based body ends at column 0 of the next line."""
    return row if column == 0 and row > start_row else row + 1


def _last_line(raw: _RawSymbol) -> int:
    return _end_line(raw.end_row, raw.end_column, raw.node.start_point.row)


def _contains(outer: _RawSymbol, inner: _RawSymbol) -> bool:
    """True when ``inner`` lies strictly inside ``outer`` (identical spans are siblings)."""
    if (outer.outer.start_byte, outer.end_byte) == (inner.outer.start_byte, inner.end_byte):
        return False
    return outer.outer.start_byte <= inner.outer.start_byte and inner.end_byte <= outer.end_byte


def _assemble_symbols(
    raws: list[_RawSymbol], source: bytes, spec: LanguageSpec
) -> tuple[list[Symbol], list[tuple[int, int, str]]]:
    """Nest definitions by byte containment and derive qualified names.

    Returns the symbols (in source order) plus ``(start, end, qualified_name)`` spans of every
    emitted symbol, used to find the innermost symbol around each reference.
    """
    raws.sort(key=lambda r: (r.outer.start_byte, -r.end_byte))
    stack: list[tuple[_RawSymbol, str, SymbolKind]] = []
    symbols: list[Symbol] = []
    owners: list[tuple[int, int, str]] = []

    by_qualified: dict[str, int] = {}  # clause folding: qualified name -> index in ``symbols``
    for raw in raws:
        while stack and not _contains(stack[-1][0], raw):
            stack.pop()
        parent_q = stack[-1][1] if stack else None
        parent_kind = stack[-1][2] if stack else None  # scopes count as classes

        if raw.receiver:
            qualified = f"{raw.receiver}.{raw.name}"
            parent_q = raw.receiver
        else:
            qualified = f"{parent_q}.{raw.name}" if parent_q else raw.name

        if raw.kind is None:  # scope: qualifies children only
            owners.append((raw.outer.start_byte, raw.end_byte, qualified))
            stack.append((raw, qualified, SymbolKind.CLASS))
            continue

        kind = raw.kind
        if kind is SymbolKind.FUNCTION and (raw.receiver or parent_kind in _CONTAINER_KINDS):
            kind = SymbolKind.METHOD
        node = raw.node
        if spec.merge_clauses and kind in (SymbolKind.FUNCTION, SymbolKind.METHOD):
            first = by_qualified.get(qualified)
            if first is not None:  # another clause of a function already seen
                symbols[first] = symbols[first].model_copy(update={"end_line": _last_line(raw)})
                owners.append((raw.outer.start_byte, raw.end_byte, qualified))
                continue
            by_qualified[qualified] = len(symbols)
        symbols.append(
            Symbol(
                name=raw.name,
                qualified_name=qualified,
                kind=kind,
                start_line=node.start_point.row + 1,
                end_line=_last_line(raw),
                signature=_signature(node, source),
                exported=spec.exported(node, raw.name),
                parent=parent_q,
                decorators=spec.decorators(node),
            )
        )
        owners.append((raw.outer.start_byte, raw.end_byte, qualified))
        stack.append((raw, qualified, kind))
    return symbols, owners


def _enclosing(owners: list[tuple[int, int, str]], position: int) -> str | None:
    best: tuple[int, str] | None = None
    for start, end, qualified in owners:
        if start <= position < end and (best is None or end - start < best[0]):
            best = (end - start, qualified)
    return best[1] if best else None


def _first(captures: dict[str, list[Node]], key: str) -> str | None:
    nodes = captures.get(key)
    return _text(nodes[0]) if nodes else None


def _build_reference(
    kind: RefKind,
    captures: dict[str, list[Node]],
    owners: list[tuple[int, int, str]],
    spec: LanguageSpec,
) -> Reference | None:
    module = _first(captures, "module")
    module_nodes = captures.get("module")
    if module_nodes and spec.module_text is not None:
        module = spec.module_text(module_nodes[0]) or None
    alias = _first(captures, "alias")
    name = _first(captures, "name")
    if name is not None and spec.capture_text is not None:
        name = spec.capture_text(captures["name"][0])
    if "wildcard" in captures:
        name = "*"
    elif _first(captures, "default") is not None:
        name, alias = "default", _first(captures, "default")
    elif _first(captures, "namespace") is not None:
        name, alias = "*", _first(captures, "namespace")
    if name is None:
        if kind is RefKind.IMPORT and module:
            name = module  # ``import os`` / ``import "side-effect"``: the module itself
        else:
            return None
    anchor_nodes = captures.get("name") or captures.get("module") or captures.get("namespace")
    anchor = anchor_nodes[0] if anchor_nodes else next(iter(captures.values()))[0]
    receiver = _first(captures, "receiver")
    if receiver is not None and spec.receiver_text is not None:
        receiver = spec.receiver_text(captures["receiver"][0])
    elif receiver is not None and spec.capture_text is not None:
        receiver = spec.capture_text(captures["receiver"][0])
    return Reference(
        kind=kind,
        name=name,
        line=anchor.start_point.row + 1,
        enclosing=_enclosing(owners, anchor.start_byte),
        module=module,
        alias=alias,
        receiver=_collapse(receiver, _MAX_RECEIVER) if receiver else None,
    )


def _assemble_references(
    matches: list[dict[str, list[Node]]],
    kinds: list[RefKind],
    owners: list[tuple[int, int, str]],
    spec: LanguageSpec,
) -> list[Reference]:
    out: list[Reference] = []
    seen: set[Reference] = set()
    for captures, kind in zip(matches, kinds, strict=True):
        ref = _build_reference(kind, captures, owners, spec)
        if ref is None:
            continue
        for item in spec.expand(ref) if spec.expand is not None else (ref,):
            if item not in seen:
                seen.add(item)
                out.append(item)
    out.sort(key=lambda r: (r.line, r.kind.value, r.name))
    return out


def parse_file(path: str, data: bytes, language: Language) -> FileParse:
    """Parse a repository file, picking the TSX grammar from the file extension."""
    return parse_source(data, language, path, tsx=path.lower().endswith(".tsx"))


def parse_cached(cache_store: ParseCache, path: str, data: bytes, language: Language) -> FileParse:
    """Parse through the content-hash cache; identical bytes at a new path reuse the entry."""
    digest = content_hash(data)
    key = content_hash(b"tsx\0" + data) if path.lower().endswith(".tsx") else digest
    hit = cache_store.get(key, FileParse)
    if hit is not None:
        return hit.model_copy(update={"path": path})
    result = parse_file(path, data, language)
    cache_store.put(key, result)
    return result
