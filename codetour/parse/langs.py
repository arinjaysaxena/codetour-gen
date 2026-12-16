"""Per-language hooks: grammar loading, decorators, export rules and containment ranges."""

from __future__ import annotations

import re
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
    if language is Language.CSHARP:
        import tree_sitter_c_sharp

        return tree_sitter_c_sharp.language()
    if language is Language.KOTLIN:
        import tree_sitter_kotlin

        return tree_sitter_kotlin.language()
    if language is Language.PHP:
        import tree_sitter_php

        return tree_sitter_php.language_php()
    if language is Language.SWIFT:
        import tree_sitter_swift

        return tree_sitter_swift.language()
    if language is Language.CPP:
        import tree_sitter_cpp

        return tree_sitter_cpp.language()
    if language is Language.SCALA:
        import tree_sitter_scala

        return tree_sitter_scala.language()
    if language is Language.RUBY:
        import tree_sitter_ruby

        return tree_sitter_ruby.language()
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


# --- Java -----------------------------------------------------------------------------------


def _java_modifiers(node: Node) -> Node | None:
    return next((c for c in node.children if c.type == "modifiers"), None)


def _java_decorators(node: Node) -> tuple[str, ...]:
    modifiers = _java_modifiers(node)
    if modifiers is None:
        return ()
    return tuple(
        _squash(_text(c)).removeprefix("@")
        for c in modifiers.children
        if c.type in ("annotation", "marker_annotation")
    )


def _java_exported(node: Node, _name: str) -> bool:
    modifiers = _java_modifiers(node)
    if modifiers is not None and any(c.type == "public" for c in modifiers.children):
        return True
    # Interface members are implicitly public.
    return node.parent is not None and node.parent.type == "interface_body"


# --- Go -------------------------------------------------------------------------------------


def _go_exported(_node: Node, name: str) -> bool:
    return name[:1].isupper()


# --- Rust -----------------------------------------------------------------------------------


def _rust_decorators(node: Node) -> tuple[str, ...]:
    found: list[str] = []
    sibling = node.prev_sibling
    while sibling is not None and sibling.type in ("attribute_item", "line_comment"):
        if sibling.type == "attribute_item":
            found.insert(0, _squash(_text(sibling)).removeprefix("#[").removesuffix("]"))
        sibling = sibling.prev_sibling
    return tuple(found)


def _rust_exported(node: Node, _name: str) -> bool:
    if any(c.type == "visibility_modifier" for c in node.children):
        return True
    parent = node.parent
    if parent is None or parent.type != "declaration_list":
        return False
    owner = parent.parent
    if owner is None:
        return False
    # Trait methods and trait-impl methods are as visible as the trait itself.
    return owner.type == "trait_item" or (
        owner.type == "impl_item" and owner.child_by_field_name("trait") is not None
    )


def _identity(node: Node) -> Node:
    return node


def _no_decorators(_node: Node) -> tuple[str, ...]:
    return ()


# --- C# -------------------------------------------------------------------------------------


def _cs_decorators(node: Node) -> tuple[str, ...]:
    found: list[str] = []
    for lst in node.children:
        if lst.type != "attribute_list":
            continue
        for attr in lst.children:
            if attr.type == "attribute":
                found.append(_squash(_text(attr)))
    return tuple(found)


def _cs_exported(node: Node, _name: str) -> bool:
    if any(c.type == "modifier" and _text(c) == "public" for c in node.children):
        return True
    # Interface members are implicitly public.
    return (
        node.parent is not None
        and node.parent.parent is not None
        and (node.parent.parent.type == "interface_declaration")
    )


# --- Kotlin ---------------------------------------------------------------------------------

_KT_ANNOTATION = re.compile(r"@(?:\w+:)?(\w+(?:\((?:[^()]|\([^()]*\))*\))?)")


def _kt_decorators(node: Node) -> tuple[str, ...]:
    found: list[str] = []
    modifiers = next((c for c in node.children if c.type == "modifiers"), None)
    if modifiers is not None:
        found.extend(
            _squash(_text(c)).removeprefix("@")
            for c in modifiers.children
            if c.type == "annotation"
        )
    # The grammar parses annotations on their own lines as expressions in front of the
    # declaration, so recover them from the preceding siblings.
    before: list[str] = []
    sibling = node.prev_sibling
    while sibling is not None and sibling.type == "annotated_expression":
        before = _KT_ANNOTATION.findall(_squash(_text(sibling))) + before
        sibling = sibling.prev_sibling
    return tuple(before + found)


def _kt_exported(node: Node, _name: str) -> bool:
    modifiers = next((c for c in node.children if c.type == "modifiers"), None)
    if modifiers is None:
        return True
    return not any(
        c.type == "visibility_modifier" and _text(c) in ("private", "protected", "internal")
        for c in modifiers.children
    )


# --- PHP ------------------------------------------------------------------------------------


def _php_decorators(node: Node) -> tuple[str, ...]:
    return tuple(
        _squash(_text(attribute))
        for lst in node.children
        if lst.type == "attribute_list"
        for group in lst.children
        if group.type == "attribute_group"
        for attribute in group.children
        if attribute.type == "attribute"
    )


def _php_exported(node: Node, _name: str) -> bool:
    return not any(
        c.type == "visibility_modifier" and _text(c) in ("private", "protected")
        for c in node.children
    )


# --- Ruby -----------------------------------------------------------------------------------

_RUBY_VISIBILITY = frozenset({"private", "protected", "public"})


def _ruby_visibility(node: Node) -> str | None:
    """``private def x`` or the nearest preceding bare ``private``/``protected``/``public``."""
    parent = node.parent
    if parent is not None and parent.type == "argument_list" and parent.parent is not None:
        keyword = parent.parent.child_by_field_name("method")
        if keyword is not None and _text(keyword) in _RUBY_VISIBILITY:
            return _text(keyword)
    sibling = node.prev_sibling
    while sibling is not None:
        if sibling.type == "identifier" and _text(sibling) in _RUBY_VISIBILITY:
            return _text(sibling)
        sibling = sibling.prev_sibling
    return None


def _ruby_exported(node: Node, _name: str) -> bool:
    return _ruby_visibility(node) not in ("private", "protected")


# --- Swift ----------------------------------------------------------------------------------


def _swift_modifiers(node: Node) -> Node | None:
    return next((c for c in node.children if c.type == "modifiers"), None)


def _swift_decorators(node: Node) -> tuple[str, ...]:
    modifiers = _swift_modifiers(node)
    if modifiers is None:
        return ()
    return tuple(
        _squash(_text(c)).removeprefix("@") for c in modifiers.children if c.type == "attribute"
    )


def _swift_exported(node: Node, _name: str) -> bool:
    """Swift defaults to ``internal``; only ``private``/``fileprivate`` hide a declaration."""
    modifiers = _swift_modifiers(node)
    if modifiers is None:
        return True
    return not any(
        c.type == "visibility_modifier" and _text(c) in ("private", "fileprivate")
        for c in modifiers.children
    )


# --- C / C++ --------------------------------------------------------------------------------


def _cpp_exported(node: Node, _name: str) -> bool:
    """``static`` functions and variables have internal linkage; everything else is visible."""
    return not any(
        c.type == "storage_class_specifier" and _text(c) == "static" for c in node.children
    )


# --- Scala ----------------------------------------------------------------------------------


def _scala_decorators(node: Node) -> tuple[str, ...]:
    return tuple(
        _squash(_text(c)).removeprefix("@") for c in node.children if c.type == "annotation"
    )


def _scala_exported(node: Node, _name: str) -> bool:
    """Scala is public by default; ``private`` and ``protected`` (qualified or not) hide it."""
    modifiers = next((c for c in node.children if c.type == "modifiers"), None)
    if modifiers is None:
        return True
    return not any(
        c.type == "access_modifier" and _text(c).startswith(("private", "protected"))
        for c in modifiers.children
    )


def _scala_import_module(node: Node) -> str:
    """The package path of an import: ``a.b`` for ``a.b.C``, ``a.b.{C, D}`` and ``a.b._``."""
    parts = [_text(c) for c in node.children if c.type == "identifier"]
    selectors = any(c.type in ("namespace_selectors", "namespace_wildcard") for c in node.children)
    return ".".join(parts if selectors else parts[:-1])


# --- Registry -------------------------------------------------------------------------------

_Exported = Callable[[Node, str], bool]


def _spec(
    query: str,
    decorators: Callable[[Node], tuple[str, ...]],
    exported: _Exported,
    outer: Callable[[Node], Node],
    module_text: Callable[[Node], str] | None = None,
) -> LanguageSpec:
    return LanguageSpec(
        query_file=query,
        decorators=decorators,
        exported=exported,
        outer=outer,
        module_text=module_text,
    )


SPECS: dict[Language, LanguageSpec] = {
    Language.PYTHON: _spec("python.scm", _py_decorators, _py_exported, _py_outer),
    Language.TYPESCRIPT: _spec("typescript.scm", _js_decorators, _js_exported, _js_outer),
    Language.JAVASCRIPT: _spec("javascript.scm", _js_decorators, _js_exported, _js_outer),
    Language.JAVA: _spec("java.scm", _java_decorators, _java_exported, _identity),
    Language.GO: _spec("go.scm", _no_decorators, _go_exported, _identity),
    Language.RUST: _spec("rust.scm", _rust_decorators, _rust_exported, _identity),
    Language.KOTLIN: _spec("kotlin.scm", _kt_decorators, _kt_exported, _identity),
    Language.RUBY: _spec("ruby.scm", _no_decorators, _ruby_exported, _identity),
    Language.SWIFT: _spec("swift.scm", _swift_decorators, _swift_exported, _identity),
    Language.SCALA: _spec(
        "scala.scm", _scala_decorators, _scala_exported, _identity, _scala_import_module
    ),
    Language.CPP: _spec("cpp.scm", _no_decorators, _cpp_exported, _identity),
    Language.PHP: _spec("php.scm", _php_decorators, _php_exported, _identity),
    Language.CSHARP: _spec("csharp.scm", _cs_decorators, _cs_exported, _identity),
}
