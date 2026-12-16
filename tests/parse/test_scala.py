from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """
package com.shop.web

import com.shop.service.OrderService
import com.shop.util._
import com.shop.model.{Order => Ord, Line}
import com.shop.ids.{Id as Ident, *}

@Singleton
class OrderController(svc: OrderService) extends BaseController with Auditable {
  @Get("/{id}")
  def find(id: Long): Order = {
    svc.lookup(id)
    helper()
    new Order(id)
    Line(1)
  }

  private def hidden(): Unit = ()
  protected[web] def guarded(): Unit = ()
}

trait Auditable extends Marker {
  def record(): Unit
}

object Registry {
  def get = 1
}

case class Point(x: Int)

enum Status {
  case Open
}

object Main extends App
"""


def test_symbol_kinds_and_qualified_names(scala: Parse) -> None:
    result = scala(SOURCE)
    assert symbol(result, "OrderController").kind is SymbolKind.CLASS
    assert symbol(result, "Auditable").kind is SymbolKind.TRAIT
    assert symbol(result, "Registry").kind is SymbolKind.CLASS
    assert symbol(result, "Point").kind is SymbolKind.CLASS
    assert symbol(result, "Status").kind is SymbolKind.ENUM
    find = symbol(result, "OrderController.find")
    assert find.kind is SymbolKind.METHOD
    assert find.parent == "OrderController"
    assert symbol(result, "Auditable.record").kind is SymbolKind.METHOD  # abstract declaration
    assert symbol(result, "Registry.get").kind is SymbolKind.METHOD


def test_visibility_and_signatures(scala: Parse) -> None:
    result = scala(SOURCE)
    assert symbol(result, "OrderController.find").exported
    assert not symbol(result, "OrderController.hidden").exported
    assert not symbol(result, "OrderController.guarded").exported
    assert symbol(result, "OrderController.find").signature.endswith("def find(id: Long): Order =")


def test_annotations_become_decorators(scala: Parse) -> None:
    result = scala(SOURCE)
    assert symbol(result, "OrderController").decorators == ("Singleton",)
    assert symbol(result, "OrderController.find").decorators == ('Get("/{id}")',)


def test_imports_keep_the_package_apart_from_the_name(scala: Parse) -> None:
    imports = {(r.module, r.name, r.alias) for r in refs(scala(SOURCE), RefKind.IMPORT)}
    assert imports == {
        ("com.shop.service", "OrderService", None),
        ("com.shop.util", "*", None),
        ("com.shop.model", "Order", "Ord"),
        ("com.shop.model", "Line", None),
        ("com.shop.ids", "Id", "Ident"),
        ("com.shop.ids", "*", None),
    }


def test_calls_and_instantiations(scala: Parse) -> None:
    result = scala(SOURCE)
    assert {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)} == {
        ("lookup", "svc", "OrderController.find"),
        ("helper", None, "OrderController.find"),
    }
    # ``new Order(id)`` and the companion ``Line(1)`` both read as construction.
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)} == {
        ("Order", "OrderController.find"),
        ("Line", "OrderController.find"),
    }


def test_first_parent_extends_and_mixins_implement(scala: Parse) -> None:
    result = scala(SOURCE)
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)} == {
        ("BaseController", "OrderController"),
        ("Marker", "Auditable"),
        ("App", "Main"),
    }
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)] == [
        ("Auditable", "OrderController")
    ]


def test_scala_three_braceless_syntax(scala: Parse) -> None:
    result = scala(
        """
        package shop

        class Service(store: Store):
          def place(order: Order): Order =
            store.save(order)

        extension (s: String) def shout: String = s.toUpperCase
        """
    )
    assert symbol(result, "Service.place").kind is SymbolKind.METHOD
    assert [(r.name, r.receiver) for r in refs(result, RefKind.CALL) if r.name == "save"] == [
        ("save", "store")
    ]
    assert not result.has_syntax_errors
