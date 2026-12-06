from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SERVICE = """
package com.shop;

import java.util.List;
import static com.shop.Util.round;
import com.shop.model.*;

@RestController
@RequestMapping("/orders")
public class OrderController extends BaseController implements Auditable, Closeable {
    @GetMapping("/{id}")
    public Order find(long id) {
        audit.record(id);
        helper();
        return new Order(id);
    }

    private void hidden() {}

    static class Row {}
}

public interface Auditable extends Marker { void record(long id); }
enum Status { OPEN }
record Point(int x) implements Shape {}
"""


def test_definitions_kinds_and_nesting(java: Parse) -> None:
    result = java(SERVICE)
    assert symbol(result, "OrderController").kind is SymbolKind.CLASS
    assert symbol(result, "OrderController.find").kind is SymbolKind.METHOD
    assert symbol(result, "OrderController.Row").kind is SymbolKind.CLASS
    assert symbol(result, "Auditable").kind is SymbolKind.INTERFACE
    assert symbol(result, "Status").kind is SymbolKind.ENUM
    assert symbol(result, "Point").kind is SymbolKind.CLASS


def test_export_follows_public_modifier_and_interface_members(java: Parse) -> None:
    result = java(SERVICE)
    assert symbol(result, "OrderController").exported
    assert symbol(result, "OrderController.find").exported
    assert not symbol(result, "OrderController.hidden").exported
    assert not symbol(result, "Status").exported
    assert symbol(result, "Auditable.record").exported


def test_annotations_are_decorators(java: Parse) -> None:
    result = java(SERVICE)
    assert symbol(result, "OrderController").decorators == (
        "RestController",
        'RequestMapping("/orders")',
    )
    assert symbol(result, "OrderController.find").decorators == ('GetMapping("/{id}")',)


def test_imports(java: Parse) -> None:
    result = java(SERVICE)
    imports = {(r.module, r.name) for r in refs(result, RefKind.IMPORT)}
    assert imports == {
        ("java.util", "List"),
        ("com.shop.Util", "round"),
        ("com.shop.model", "*"),
    }


def test_calls_instantiation_and_inheritance(java: Parse) -> None:
    result = java(SERVICE)
    calls = {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)}
    assert calls == {
        ("record", "audit", "OrderController.find"),
        ("helper", None, "OrderController.find"),
    }
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)} == {
        ("Order", "OrderController.find")
    }
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)} == {
        ("BaseController", "OrderController"),
        ("Marker", "Auditable"),
    }
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)} == {
        ("Auditable", "OrderController"),
        ("Closeable", "OrderController"),
        ("Shape", "Point"),
    }


def test_generic_supertypes_and_constructors(java: Parse) -> None:
    result = java(
        """
        class Box<T> extends Base<T> implements Comparable<Box<T>> {
            Box() { this.items = new ArrayList<T>(); }
        }
        """
    )
    assert symbol(result, "Box.Box").kind is SymbolKind.METHOD
    assert {r.name for r in refs(result, RefKind.EXTENDS)} == {"Base"}
    assert {r.name for r in refs(result, RefKind.IMPLEMENTS)} == {"Comparable"}
    assert {r.name for r in refs(result, RefKind.INSTANTIATE)} == {"ArrayList"}
