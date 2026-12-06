from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol


def test_classes_functions_and_methods_are_qualified(py: Parse) -> None:
    result = py(
        """
        class Order:
            def total(self) -> int:
                return 1

            class Meta:
                pass

        def build(x):
            def inner():
                pass
        """
    )
    assert symbol(result, "Order").kind is SymbolKind.CLASS
    assert symbol(result, "Order.total").kind is SymbolKind.METHOD
    assert symbol(result, "Order.total").parent == "Order"
    assert symbol(result, "Order.Meta").kind is SymbolKind.CLASS
    assert symbol(result, "build").kind is SymbolKind.FUNCTION
    assert symbol(result, "build.inner").kind is SymbolKind.FUNCTION


def test_signature_spans_multiline_headers_without_body(py: Parse) -> None:
    result = py(
        """
        def place(
            order: Order,
            *,
            retries: int = 3,
        ) -> Receipt:
            return None
        """
    )
    assert symbol(result, "place").signature == (
        "def place(order: Order, *, retries: int = 3) -> Receipt"
    )


def test_line_numbers_are_one_based(py: Parse) -> None:
    result = py("\n\ndef f():\n    pass\n")
    s = symbol(result, "f")
    assert (s.start_line, s.end_line) == (3, 4)


def test_decorators_are_captured_and_attributed_to_the_definition(py: Parse) -> None:
    result = py(
        """
        @app.get("/orders/{id}")
        @cached
        async def read(id: int):
            return load(id)
        """
    )
    s = symbol(result, "read")
    assert s.decorators == ('app.get("/orders/{id}")', "cached")
    assert s.start_line == 4
    decorator_call = next(r for r in refs(result, RefKind.CALL) if r.name == "get")
    assert decorator_call.enclosing == "read"
    assert decorator_call.receiver == "app"


def test_exported_follows_underscore_convention(py: Parse) -> None:
    result = py("def public(): ...\ndef _private(): ...\nclass __Dunder__: ...\n")
    assert symbol(result, "public").exported
    assert not symbol(result, "_private").exported
    assert symbol(result, "__Dunder__").exported


def test_import_forms(py: Parse) -> None:
    result = py(
        """
        import os, sys as s
        import a.b.c
        from pkg.mod import thing, other as alias
        from . import sibling
        from ..up import value
        from pkg import *
        """
    )
    imports = {(r.module, r.name, r.alias) for r in refs(result, RefKind.IMPORT)}
    assert imports == {
        ("os", "os", None),
        ("sys", "sys", "s"),
        ("a.b.c", "a.b.c", None),
        ("pkg.mod", "thing", None),
        ("pkg.mod", "other", "alias"),
        (".", "sibling", None),
        ("..up", "value", None),
        ("pkg", "*", None),
    }


def test_calls_record_receiver_and_enclosing_symbol(py: Parse) -> None:
    result = py(
        """
        class Service:
            def run(self):
                self.repo.save(1)
                helper()
                Order()

        top_level()
        """
    )
    calls = {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)}
    assert calls == {
        ("save", "self.repo", "Service.run"),
        ("helper", None, "Service.run"),
        ("Order", None, "Service.run"),
        ("top_level", None, None),
    }


def test_base_classes_become_extends_references(py: Parse) -> None:
    result = py("class A(B, pkg.C, metaclass=Meta): pass\n")
    extends = [(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)]
    assert sorted(extends) == [("B", "A"), ("C", "A")]


def test_syntax_errors_are_flagged_but_valid_parts_survive(py: Parse) -> None:
    result = py("def ok():\n    pass\n\ndef broken(:\n    pass\n")
    assert result.has_syntax_errors
    assert symbol(result, "ok")


def test_clean_file_has_no_syntax_errors(py: Parse) -> None:
    assert not py("x = 1\n").has_syntax_errors


def test_nonascii_names_and_source(py: Parse) -> None:
    result = py("def grüße():\n    return 'ü'\n")
    assert symbol(result, "grüße").start_line == 1
