from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """
package com.shop.web

import com.shop.service.OrderService
import com.shop.util.*
import com.shop.model.Order as Ord

@RestController
@RequestMapping("/orders")
class OrderController(private val svc: OrderService) : BaseController(), Auditable {
    @GetMapping("/{id}")
    fun find(id: Long): Order {
        svc.lookup(id)
        helper()
        return Order(id)
    }

    private fun hidden() {}

    companion object {
        fun make() = 1
    }
}

interface Auditable : Marker {
    fun record()
}

object Registry {
    fun get() = 1
}

data class Point(val x: Int)

enum class Status {
    OPEN
}

fun main(args: Array<String>) {
}
"""


def test_symbol_kinds_and_qualified_names(kotlin: Parse) -> None:
    result = kotlin(SOURCE)
    assert symbol(result, "OrderController").kind is SymbolKind.CLASS
    assert symbol(result, "OrderController.find").kind is SymbolKind.METHOD
    assert symbol(result, "OrderController.make").kind is SymbolKind.METHOD  # companion member
    assert symbol(result, "Auditable").kind is SymbolKind.INTERFACE
    assert symbol(result, "Registry").kind is SymbolKind.CLASS
    assert symbol(result, "Point").kind is SymbolKind.CLASS
    assert symbol(result, "Status").kind is SymbolKind.ENUM
    assert symbol(result, "main").kind is SymbolKind.FUNCTION


def test_visibility_and_signatures(kotlin: Parse) -> None:
    result = kotlin(SOURCE)
    assert symbol(result, "OrderController.find").exported
    assert not symbol(result, "OrderController.hidden").exported
    # An annotation on its own line is not part of the header.
    assert symbol(result, "OrderController.find").signature == "fun find(id: Long): Order"


def test_annotations_on_their_own_lines_become_decorators(kotlin: Parse) -> None:
    result = kotlin(SOURCE)
    assert symbol(result, "OrderController").decorators == (
        "RestController",
        'RequestMapping("/orders")',
    )
    assert symbol(result, "OrderController.find").decorators == ('GetMapping("/{id}")',)


def test_imports(kotlin: Parse) -> None:
    imports = {(r.module, r.name, r.alias) for r in refs(kotlin(SOURCE), RefKind.IMPORT)}
    assert imports == {
        ("com.shop.service.OrderService", "OrderService", None),
        ("com.shop.util", "*", None),
        ("com.shop.model.Order", "Order", "Ord"),
    }


def test_calls_and_constructor_calls(kotlin: Parse) -> None:
    result = kotlin(SOURCE)
    assert {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)} == {
        ("lookup", "svc", "OrderController.find"),
        ("helper", None, "OrderController.find"),
    }
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)] == [
        ("Order", "OrderController.find")
    ]


def test_superclass_call_versus_interface(kotlin: Parse) -> None:
    result = kotlin(SOURCE)
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)} == {
        ("BaseController", "OrderController"),
        ("Marker", "Auditable"),
    }
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)] == [
        ("Auditable", "OrderController")
    ]
