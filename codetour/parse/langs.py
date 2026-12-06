"""Per-language hooks: grammar loading, decorators, export rules and containment ranges."""

from __future__ import annotations

from collections.abc import Callable

from tree_sitter import Node

from codetour.parse.core import LanguageSpec
from codetour.scan.languages import Language


def _text(node: Node) -> str:
    return (node.text or b"").decode("utf-8", errors="replace")


def _squash(text: str) -> str:
    return " ".join(text.split())


def grammar_pointer(language: Language, *, tsx: bool = False) -> object:
    """Import the grammar package lazily so an unused language costs nothing."""
    if language is Language.PYTHON:
        import tree_sitter_python

        return tree_sitter_python.language()
    if language is Language.TYPESCRIPT:
        import tree_sitter_typescript

        return (
            tree_sitter_typescript.language_tsx()
            if tsx
            else tree_sitter_typescript.language_typescript()
        )
    if language is Language.JAVASCRIPT:
        import tree_sitter_javascript

        return tree_sitter_javascript.language()
    if language is Language.JAVA:
        import tree_sitter_java

        return tree_sitter_java.language()
    if language is Language.GO:
        import tree_sitter_go

        return tree_sitter_go.language()
    import tree_sitter_rust

    return tree_sitter_rust.language()


# --- Python ---------------------------------------------------------------------------------


def _py_decorators(node: Node) -> tuple[str, ...]:
    parent = node.parent
    if parent is None or parent.type != "decorated_definition":
        return ()
    return tuple(
        _squash(_text(child)).removeprefix("@").strip()
        for child in parent.children
        if child.type == "decorator"
    )


def _py_exported(_node: Node, name: str) -> bool:
    return not name.startswith("_") or (name.startswith("__") and name.endswith("__"))


def _py_outer(node: Node) -> Node:
    parent = node.parent
    return parent if parent is not None and parent.type == "decorated_definition" else node


# --- TypeScript / JavaScript ----------------------------------------------------------------


def _export_wrapper(node: Node) -> Node | None:
    """The ``export`` statement that directly wraps this definition, if any."""
    target = node
    if node.type == "variable_declarator":
        declaration = node.parent
        if declaration is None or declaration.type not in (
            "lexical_declaration",
            "variable_declaration",
        ):
            return None
        target = declaration
    parent = target.parent
    return parent if parent is not None and parent.type == "export_statement" else None


def _js_decorators(node: Node) -> tuple[str, ...]:
    found: list[Node] = [c for c in node.children if c.type == "decorator"]
    sibling = node.prev_sibling
    while sibling is not None and sibling.type == "decorator":
        found.insert(0, sibling)
        sibling = sibling.prev_sibling
    wrapper = _export_wrapper(node)
    if wrapper is not None:
        found = [c for c in wrapper.children if c.type == "decorator"] + found
    return tuple(_squash(_text(d)).removeprefix("@").strip() for d in found)


def _js_exported(node: Node, _name: str) -> bool:
    return _export_wrapper(node) is not None


def _js_outer(node: Node) -> Node:
    return _export_wrapper(node) or node


# --- Registry -------------------------------------------------------------------------------

_Exported = Callable[[Node, str], bool]


def _spec(
    query: str,
    decorators: Callable[[Node], tuple[str, ...]],
    exported: _Exported,
    outer: Callable[[Node], Node],
) -> LanguageSpec:
    return LanguageSpec(
        query_file=query,
        decorators=decorators,
        exported=exported,
        outer=outer,
    )


SPECS: dict[Language, LanguageSpec] = {
    Language.PYTHON: _spec("python.scm", _py_decorators, _py_exported, _py_outer),
    Language.TYPESCRIPT: _spec("typescript.scm", _js_decorators, _js_exported, _js_outer),
    Language.JAVASCRIPT: _spec("javascript.scm", _js_decorators, _js_exported, _js_outer),
}
