"""Per-language hooks: grammar loading, decorators, export rules and containment ranges."""

from __future__ import annotations

import ctypes
import re
from collections.abc import Callable

from tree_sitter import Node

from codetour.parse.core import LanguageSpec
from codetour.parse.models import Reference
from codetour.scan.languages import Language


def _text(node: Node) -> str:
    return (node.text or b"").decode("utf-8", errors="replace")


def _squash(text: str) -> str:
    return " ".join(text.split())


def _as_capsule(pointer: object) -> object:
    """tree-sitter-perl returns the address of its grammar where the others return a capsule;
    py-tree-sitter deprecates the address, so wrap it the way the other bindings do."""
    if not isinstance(pointer, int):
        return pointer
    new = ctypes.pythonapi.PyCapsule_New
    new.restype = ctypes.py_object
    new.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
    return new(pointer, b"tree_sitter.Language", None)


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
    if language is Language.ELIXIR:
        import tree_sitter_elixir

        return tree_sitter_elixir.language()
    if language is Language.LUA:
        import tree_sitter_lua

        return tree_sitter_lua.language()
    if language is Language.DART:
        import tree_sitter_dart

        return tree_sitter_dart.language()
    if language is Language.ZIG:
        import tree_sitter_zig

        return tree_sitter_zig.language()
    if language is Language.HASKELL:
        import tree_sitter_haskell

        return tree_sitter_haskell.language()
    if language is Language.JULIA:
        import tree_sitter_julia

        return tree_sitter_julia.language()
    if language is Language.OCAML:
        import tree_sitter_ocaml

        return tree_sitter_ocaml.language_ocaml()
    if language is Language.BASH:
        import tree_sitter_bash

        return tree_sitter_bash.language()
    if language is Language.FSHARP:
        import tree_sitter_fsharp

        return tree_sitter_fsharp.language()
    if language is Language.PERL:
        import tree_sitter_perl

        return _as_capsule(tree_sitter_perl.language())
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


# --- Elixir ---------------------------------------------------------------------------------

_EX_DEFINERS = frozenset(
    {
        "def",
        "defp",
        "defmacro",
        "defmacrop",
        "defguard",
        "defguardp",
        "defdelegate",
        "defn",
        "defnp",
    }
)
_EX_PRIVATE = frozenset({"defp", "defmacrop", "defguardp", "defnp"})


def _ex_keyword(node: Node) -> str:
    """The macro a ``call`` node invokes (``def``, ``defmodule``, ...); empty for anything else."""
    target = node.child_by_field_name("target")
    return _text(target) if target is not None and target.type == "identifier" else ""


def _ex_exported(node: Node, _name: str) -> bool:
    return _ex_keyword(node) not in _EX_PRIVATE


def _ex_text(node: Node) -> str:
    """Modules are named by their last segment: ``Shop.Orders`` is ``Orders``.

    ``defimpl Printable, for: Order`` is a class of its own, ``Printable.Order``, so that its
    functions do not collide with the protocol's declarations.
    """
    text = _text(node)
    if node.type != "alias":
        return text
    last = text.rsplit(".", 1)[-1]
    call = node.parent.parent if node.parent is not None else None
    if call is not None and call.type == "call" and _ex_keyword(call) == "defimpl":
        for pair in _ex_descendants(call, "pair"):
            key, value = pair.child_by_field_name("key"), pair.child_by_field_name("value")
            if key is not None and value is not None and _text(key).strip() == "for:":
                return f"{last}.{_text(value).rsplit('.', 1)[-1]}"
        return f"{last}.Any"
    return last


def _ex_descendants(node: Node, kind: str) -> list[Node]:
    out: list[Node] = []
    for child in node.children:
        if child.type == kind:
            out.append(child)
        elif child.type in ("arguments", "keywords"):
            out.extend(_ex_descendants(child, kind))
    return out


def _ex_module_text(node: Node) -> str:
    """The module path an ``alias``/``import``/``use`` brings in.

    ``alias Shop.Orders`` gives ``Shop`` (the last segment is the name), while the left side of
    ``alias Shop.{Orders, Items}`` is already the whole prefix.
    """
    text = _text(node)
    parent = node.parent
    if parent is not None and parent.type == "dot":
        return text
    return text.rpartition(".")[0]


def _ex_skip_reference(node: Node) -> bool:
    """A call that is the header of a ``def`` (``def create(attrs) when is_map(attrs)``)."""
    if node.type != "call":
        return False
    ancestor = node.parent
    while ancestor is not None:  # ``@spec create(map) :: Order.t()`` and other attributes
        if ancestor.type == "unary_operator" and _text(ancestor).startswith("@"):
            return True
        ancestor = ancestor.parent
    parent = node.parent
    if parent is not None and parent.type == "binary_operator":  # ``when`` guards
        parent = parent.parent
    if parent is None or parent.type != "arguments" or parent.parent is None:
        return False
    return _ex_keyword(parent.parent) in _EX_DEFINERS


# --- Lua ------------------------------------------------------------------------------------


def _lua_exported(node: Node, _name: str) -> bool:
    """Everything is public except a ``local`` function; local tables are the module itself."""
    if node.type == "function_declaration":
        return not _text(node).startswith("local")
    parent = node.parent
    if parent is None or parent.type != "variable_declaration":
        return True
    values = next((c for c in node.children if c.type == "expression_list"), None)
    first = values.named_children[0] if values is not None and values.named_children else None
    return first is None or first.type != "function_definition"


# --- Zig ------------------------------------------------------------------------------------


def _zig_exported(node: Node, _name: str) -> bool:
    """A declaration is public with ``pub`` (or ``export`` for a function with C linkage)."""
    return any(c.type in ("pub", "export") for c in node.children)


# --- Haskell --------------------------------------------------------------------------------

_HS_NAME = re.compile(r"[A-Za-z_][\w']*")


def _hs_root(node: Node) -> Node:
    while node.parent is not None:
        node = node.parent
    return node


def _hs_exports(root: Node) -> set[str] | None:
    """Names listed in the module's export list, or None when everything is exported."""
    for child in root.children:
        if child.type == "header":
            exports = child.child_by_field_name("exports")
            if exports is None:
                return None
            return set(_HS_NAME.findall(_text(exports)))
    return None


def _hs_exported(node: Node, name: str) -> bool:
    """Public when the module has no export list or the list names the symbol (or its class).

    Members of a class or instance follow the class: instance methods are always visible.
    """
    ancestor = node.parent
    owner: str | None = None
    while ancestor is not None:
        if ancestor.type == "instance_declarations":
            return True
        if ancestor.type == "class_declarations" and ancestor.parent is not None:
            owner_node = ancestor.parent.child_by_field_name("name")
            owner = _text(owner_node) if owner_node is not None else None
            break
        ancestor = ancestor.parent
    listed = _hs_exports(_hs_root(node))
    if listed is None:
        return True
    return name in listed or (owner is not None and owner in listed)


def _hs_spelled(node: Node) -> str:
    """The type constructor an instance head names: ``(Maybe a)`` and ``Either e a`` are ``Maybe``
    and ``Either``; a list is ``List``. A qualifier node includes its trailing dot (``M.``)."""
    if node.type == "module":
        return _text(node).rstrip(".")
    while True:
        if node.type == "parens":
            inner = node.child_by_field_name("type") or next(
                (c for c in node.children if c.is_named), None
            )
            if inner is None:
                break
            node = inner
        elif node.type == "apply":
            head = node.child_by_field_name("constructor")
            if head is None:
                break
            node = head
        elif node.type == "list":
            return "List"
        elif node.type == "tuple":
            return "Tuple"
        else:
            break
    return _text(node)


def _hs_skip_reference(node: Node) -> bool:
    """A constructor applied inside a pattern destructures a value; it builds nothing."""
    current = node
    while current.parent is not None:
        parent = current.parent
        if current.type == "patterns":
            return True
        for index, child in enumerate(parent.children):
            if child.id == current.id:
                if parent.field_name_for_child(index) == "pattern":
                    return True
                break
        current = parent
    return False


# --- Julia ----------------------------------------------------------------------------------

_JL_BODIES = frozenset({"source_file", "module_definition"})
_JL_WRAPPERS = frozenset({"typed_expression", "where_expression"})


def _jl_exports(root: Node) -> set[str] | None:
    """Names of every ``export`` in the file's modules, or None when nothing is exported."""
    names: set[str] = set()
    found = False
    pending = [root]
    while pending:
        for child in pending.pop().children:
            if child.type == "module_definition":
                pending.append(child)
            elif child.type == "export_statement":
                found = True
                names.update(
                    _text(c).lstrip("@")
                    for c in child.children
                    if c.type in ("identifier", "macro_identifier")
                )
    return names if found else None


def _jl_exported(node: Node, name: str) -> bool:
    """Public when listed in an ``export``; without any ``export`` everything but ``_x`` is."""
    root = node
    while root.parent is not None:
        root = root.parent
    listed = _jl_exports(root)
    if listed is None:
        return not name.startswith("_")
    return name in listed


def _jl_module(node: Node) -> str:
    """The name an import binds: the last component (``Shop.Models`` and ``..Models`` bind
    ``Models``); an ``include`` path is kept whole."""
    if node.type in ("content", "string_content"):
        return _text(node)
    return _text(node).rsplit(".", 1)[-1].strip()


def _jl_skip_reference(node: Node) -> bool:
    """A call that is really the head of a method definition: ``f(x::T) = ...`` or a signature."""
    if node.type != "call_expression":
        return False
    current = node
    parent = current.parent
    while (
        parent is not None and parent.type in _JL_WRAPPERS and parent.children[0].id == current.id
    ):
        current, parent = parent, parent.parent
    if parent is None:
        return False
    if parent.type == "signature":
        return True
    return parent.type == "assignment" and parent.children[0].id == current.id


# --- OCaml ----------------------------------------------------------------------------------


def _ml_exported(_node: Node, name: str) -> bool:
    """Everything in a ``.ml`` file is public (interfaces in ``.mli`` files are not read) except
    names that start with an underscore."""
    return not name.startswith("_")


def _ml_module(node: Node) -> str:
    """The module an import or qualified name stands for: the last component of its path, so that
    ``open Shop.Models`` and ``Shop.Models.total`` both mean ``Models``. A name that is no path
    (the alias of ``module M = Util``) is kept as it is."""
    return _text(node).rsplit(".", 1)[-1].strip()


# --- Perl -----------------------------------------------------------------------------------


def _pl_exported(_node: Node, name: str) -> bool:
    """Perl has no visibility; a leading underscore is the convention for private subs."""
    return not name.startswith("_")


def _pl_spelled(node: Node) -> str:
    """A package is known by the last component of its name (``Shop::Order`` is ``Order``): the
    file declares it, and a call or ``use`` names it in full. A called function drops its package
    and ``&`` sigil."""
    text = _text(node).strip()
    if node.type in ("package", "function"):
        return text.removeprefix("&").rsplit("::", 1)[-1]
    return text


def _pl_receiver(node: Node) -> str:
    """What a call is made on: the package of ``Shop::Util::fmt(...)``, ``self`` for ``$self``,
    ``__PACKAGE__`` and ``shift``, ``cls`` for ``$class``, other variables without their sigil."""
    text = _text(node).strip()
    if node.type == "function":
        return text.removeprefix("&").rpartition("::")[0]
    if text in ("__PACKAGE__", "shift", "$self"):
        return "self"
    if text == "$class":
        return "cls"
    return text.removeprefix("$").removesuffix("::")


def _pl_tail(node: Node) -> Node | None:
    """``package Shop::Order;`` owns everything up to the next ``package`` statement."""
    if any(c.type == "block" for c in node.children):
        return None
    last: Node | None = None
    sibling = node.next_named_sibling
    while sibling is not None and sibling.type not in ("package_statement", "eof_marker"):
        last = sibling
        sibling = sibling.next_named_sibling
    return last


def _pl_expand(ref: Reference) -> tuple[Reference, ...]:
    """``use parent qw(A B)`` and ``@ISA = qw(A B)`` name several packages in one word list."""
    words = ref.name.split()
    if ref.name == "lib" or len(words) < 2:
        return (ref,)
    return tuple(
        ref.model_copy(update={"name": w, "module": w if ref.module == ref.name else ref.module})
        for w in words
    )


# --- Bash -----------------------------------------------------------------------------------

_SH_SUBSTITUTION = re.compile(r"\$\([^()]*\)|\$\{[^{}]*\}|\$[A-Za-z_]\w*|`[^`]*`")


def _sh_exported(_node: Node, name: str) -> bool:
    """Shell has no visibility; a leading underscore is the convention for private functions."""
    return not name.startswith("_")


def _sh_source_path(node: Node) -> str:
    """The file a ``source`` or ``.`` command names, as far as it is spelled out.

    Quotes are dropped. A path built from a variable or a command (``"$(dirname "$0")/lib/x.sh"``)
    keeps its literal tail behind a leading ``$``, the mark of a path that is computed when the
    script runs. A path with nothing literal left (``source "$file"``) is no import at all.
    """
    text = _text(node).replace('"', "").replace("'", "")
    dynamic = False
    while True:  # nested substitutions peel off from the inside
        text, count = _SH_SUBSTITUTION.subn("\x00", text)
        if count == 0:
            break
        dynamic = True
    literal = text.rsplit("\x00", 1)[-1]
    if not literal.strip("/ "):
        return ""
    return "$" + literal if dynamic else literal


# --- F# -------------------------------------------------------------------------------------

_FS_PRIVATE = frozenset({"private", "internal"})
_FS_ATTRIBUTE_HOLDERS = frozenset({"declaration_expression", "type_definition"})


def _fs_exported(node: Node, name: str) -> bool:
    """Public unless the header says ``private`` or ``internal``, or the name starts with ``_``.

    The modifier sits in the definition's header: directly on it, or on the left-hand side of a
    ``let`` or the name of a type or member.
    """
    if name.startswith("_"):
        return False
    for child in node.children:
        if child.type == "access_modifier" and _text(child) in _FS_PRIVATE:
            return False
        header = child.type in ("function_declaration_left", "type_name", "property_or_ident")
        if header and any(
            c.type == "access_modifier" and _text(c) in _FS_PRIVATE for c in child.children
        ):
            return False
    return True


def _fs_decorators(node: Node) -> tuple[str, ...]:
    """Attributes (``[<EntryPoint>]``) are children of the declaration around the definition."""
    holder = node.parent
    if holder is None or holder.type not in _FS_ATTRIBUTE_HOLDERS:
        return ()
    names: list[str] = []
    for group in holder.children:
        if group.type != "attributes":
            continue
        for attribute in group.children:
            if attribute.type == "attribute":
                name = _squash(_text(attribute)).split("(")[0].strip()
                names.append(name.removesuffix("Attribute"))
    return tuple(names)


def _fs_long_name(node: Node) -> str:
    return "".join(_text(node).split())


def _fs_module(node: Node) -> str:
    """The module path of an ``open``, as written (``Shop.Model``)."""
    return _fs_long_name(node)


def _fs_skip_reference(node: Node) -> bool:
    """``items[i] <- x`` and ``items[i]`` index a value; only a space makes ``f [i]`` a call."""
    function = node.children[0] if node.type == "application_expression" and node.children else None
    after = function.next_sibling if function is not None else None
    return (
        function is not None
        and after is not None
        and after.type == "list_expression"
        and after.start_byte == function.end_byte
    )


def _fs_declares(root: Node) -> tuple[str, ...]:
    """The namespaces and top-level modules a file declares (``namespace Shop``, ``module A.B``)."""
    names: list[str] = []
    for child in root.children:
        if child.type in ("namespace", "named_module"):
            for part in child.children:
                if part.type == "long_identifier":
                    names.append(_fs_long_name(part))
                    break
    return tuple(dict.fromkeys(names))


# --- Dart -----------------------------------------------------------------------------------


def _dart_exported(_node: Node, name: str) -> bool:
    """Dart privacy is a leading underscore on the name."""
    return not name.startswith("_")


def _dart_decorators(node: Node) -> tuple[str, ...]:
    """Annotations are siblings that precede the declaration (``@override``, ``@immutable``)."""
    names: list[str] = []
    sibling = node.prev_sibling
    while sibling is not None and sibling.type == "annotation":
        names.append(_squash(_text(sibling)).removeprefix("@").split("(")[0])
        sibling = sibling.prev_sibling
    return tuple(reversed(names))


def _dart_tail(node: Node) -> Node | None:
    """The body that follows a signature; an abstract member has none."""
    following = node.next_sibling
    return following if following is not None and following.type == "function_body" else None


def _dart_module_text(node: Node) -> str:
    """``'package:shop/a.dart'`` without the quotes."""
    return _text(node).strip().strip("\"'")


def _dart_skip_reference(node: Node) -> bool:
    """Only the first call of a chain has a known receiver: ``c`` in ``a.b().c()`` has none."""
    name = node.prev_sibling
    if name is None or name.type != "selector":
        return False
    before = name.prev_sibling
    return before is not None and before.type == "selector"


# --- Registry -------------------------------------------------------------------------------

_Exported = Callable[[Node, str], bool]


def _spec(
    query: str,
    decorators: Callable[[Node], tuple[str, ...]],
    exported: _Exported,
    outer: Callable[[Node], Node],
    module_text: Callable[[Node], str] | None = None,
    capture_text: Callable[[Node], str] | None = None,
    skip_reference: Callable[[Node], bool] | None = None,
    merge_clauses: bool = False,
    tail: Callable[[Node], Node | None] | None = None,
    receiver_text: Callable[[Node], str] | None = None,
    expand: Callable[[Reference], tuple[Reference, ...]] | None = None,
    declares: Callable[[Node], tuple[str, ...]] | None = None,
) -> LanguageSpec:
    return LanguageSpec(
        query_file=query,
        decorators=decorators,
        exported=exported,
        outer=outer,
        module_text=module_text,
        capture_text=capture_text,
        skip_reference=skip_reference,
        merge_clauses=merge_clauses,
        tail=tail,
        receiver_text=receiver_text,
        expand=expand,
        declares=declares,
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
    Language.ELIXIR: _spec(
        "elixir.scm",
        _no_decorators,
        _ex_exported,
        _identity,
        _ex_module_text,
        _ex_text,
        _ex_skip_reference,
        merge_clauses=True,
    ),
    Language.DART: _spec(
        "dart.scm",
        _dart_decorators,
        _dart_exported,
        _identity,
        _dart_module_text,
        skip_reference=_dart_skip_reference,
        tail=_dart_tail,
    ),
    Language.HASKELL: _spec(
        "haskell.scm",
        _no_decorators,
        _hs_exported,
        _identity,
        capture_text=_hs_spelled,
        skip_reference=_hs_skip_reference,
        merge_clauses=True,
    ),
    Language.JULIA: _spec(
        "julia.scm",
        _no_decorators,
        _jl_exported,
        _identity,
        _jl_module,
        skip_reference=_jl_skip_reference,
        merge_clauses=True,
    ),
    Language.OCAML: _spec(
        "ocaml.scm",
        _no_decorators,
        _ml_exported,
        _identity,
        _ml_module,
        capture_text=_ml_module,
    ),
    Language.BASH: _spec(
        "bash.scm", _no_decorators, _sh_exported, _identity, module_text=_sh_source_path
    ),
    Language.FSHARP: _spec(
        "fsharp.scm",
        _fs_decorators,
        _fs_exported,
        _identity,
        module_text=_fs_module,
        skip_reference=_fs_skip_reference,
        declares=_fs_declares,
    ),
    Language.PERL: _spec(
        "perl.scm",
        _no_decorators,
        _pl_exported,
        _identity,
        capture_text=_pl_spelled,
        tail=_pl_tail,
        receiver_text=_pl_receiver,
        expand=_pl_expand,
    ),
    Language.ZIG: _spec("zig.scm", _no_decorators, _zig_exported, _identity),
    Language.LUA: _spec("lua.scm", _no_decorators, _lua_exported, _identity),
    Language.CPP: _spec("cpp.scm", _no_decorators, _cpp_exported, _identity),
    Language.PHP: _spec("php.scm", _php_decorators, _php_exported, _identity),
    Language.CSHARP: _spec("csharp.scm", _cs_decorators, _cs_exported, _identity),
}
