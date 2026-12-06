from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SRC = """
package orders

import (
    "fmt"
    str "strings"
    _ "embed"
)
import "os"

type Order struct {
    Base
    *Audit
    items []string
}

type Store interface{ Save(o Order) error }
type ID = string
type Names []string

func (o *Order) Add(item string) {
    fmt.Println(item)
    helper()
    s := &Order{}
    t := other.Thing{}
    _, _ = s, t
}

func (s Store2[T]) Get() {}

func New() *Order { return &Order{} }
func helper() {}
"""


def test_type_and_function_definitions(go: Parse) -> None:
    result = go(SRC)
    assert symbol(result, "Order").kind is SymbolKind.STRUCT
    assert symbol(result, "Store").kind is SymbolKind.INTERFACE
    assert symbol(result, "ID").kind is SymbolKind.TYPE_ALIAS
    assert symbol(result, "Names").kind is SymbolKind.TYPE_ALIAS
    assert symbol(result, "New").kind is SymbolKind.FUNCTION


def test_methods_are_qualified_by_receiver_type(go: Parse) -> None:
    result = go(SRC)
    add = symbol(result, "Order.Add")
    assert add.kind is SymbolKind.METHOD
    assert add.parent == "Order"
    assert add.signature == "func (o *Order) Add(item string)"
    assert symbol(result, "Store2.Get").kind is SymbolKind.METHOD


def test_exported_means_capitalised(go: Parse) -> None:
    result = go(SRC)
    assert symbol(result, "New").exported
    assert not symbol(result, "helper").exported
    assert symbol(result, "Order.Add").exported


def test_imports_with_aliases(go: Parse) -> None:
    result = go(SRC)
    imports = {(r.module, r.alias) for r in refs(result, RefKind.IMPORT)}
    assert imports == {("fmt", None), ("strings", "str"), ("embed", "_"), ("os", None)}


def test_calls_and_composite_literals(go: Parse) -> None:
    result = go(SRC)
    calls = {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)}
    assert calls == {("Println", "fmt", "Order.Add"), ("helper", None, "Order.Add")}
    inst = {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)}
    assert inst == {
        ("Order", None, "Order.Add"),
        ("Thing", "other", "Order.Add"),
        ("Order", None, "New"),
    }


def test_embedded_fields_are_extends_but_named_fields_are_not(go: Parse) -> None:
    result = go(SRC)
    extends = {(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)}
    assert extends == {("Base", "Order"), ("Audit", "Order")}
