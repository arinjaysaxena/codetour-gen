from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """
using System;
using Shop.Services;
using Alias = Shop.Models.Order;

namespace Shop.Web
{
    [ApiController]
    [Route("orders")]
    public class OrdersController : ControllerBase, IDisposable
    {
        public OrdersController(Svc s) {}

        [HttpGet("{id}")]
        public Order Get(int id)
        {
            var o = new Order();
            Svc.Run();
            helper();
            return o;
        }

        private void Hidden() {}
    }

    public interface IFoo : IBar { void M(); }
    public record R(int A);
    public struct S {}
    public enum E { A }
}
"""


def test_symbols_kinds_and_qualified_names(csharp: Parse) -> None:
    result = csharp(SOURCE)
    assert symbol(result, "OrdersController").kind is SymbolKind.CLASS
    assert symbol(result, "OrdersController.Get").kind is SymbolKind.METHOD
    assert symbol(result, "IFoo").kind is SymbolKind.INTERFACE
    assert symbol(result, "IFoo.M").kind is SymbolKind.METHOD
    assert symbol(result, "R").kind is SymbolKind.CLASS
    assert symbol(result, "S").kind is SymbolKind.STRUCT
    assert symbol(result, "E").kind is SymbolKind.ENUM


def test_exported_follows_the_public_modifier(csharp: Parse) -> None:
    result = csharp(SOURCE)
    assert symbol(result, "OrdersController.Get").exported
    assert not symbol(result, "OrdersController.Hidden").exported
    assert symbol(result, "IFoo.M").exported


def test_attributes_are_decorators(csharp: Parse) -> None:
    result = csharp(SOURCE)
    assert symbol(result, "OrdersController").decorators == ("ApiController", 'Route("orders")')
    assert symbol(result, "OrdersController.Get").decorators == ('HttpGet("{id}")',)


def test_using_directives(csharp: Parse) -> None:
    imports = {(r.module, r.name, r.alias) for r in refs(csharp(SOURCE), RefKind.IMPORT)}
    assert imports == {
        ("System", "*", None),
        ("Shop.Services", "*", None),
        ("Shop.Models", "Order", "Alias"),
    }


def test_calls_and_instantiation_know_their_enclosing_symbol(csharp: Parse) -> None:
    result = csharp(SOURCE)
    calls = {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)}
    assert calls == {
        ("Run", "Svc", "OrdersController.Get"),
        ("helper", None, "OrdersController.Get"),
    }
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)] == [
        ("Order", "OrdersController.Get")
    ]


def test_interface_naming_convention_splits_base_types(csharp: Parse) -> None:
    result = csharp(SOURCE)
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)] == [
        ("ControllerBase", "OrdersController")
    ]
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)} == {
        ("IDisposable", "OrdersController"),
        ("IBar", "IFoo"),
    }


def test_file_scoped_namespace_and_generics(csharp: Parse) -> None:
    result = csharp(
        """
        namespace Shop;
        public class Repo : Base<int>, IRepo<Order>
        {
            public void Run() { items.Add<int>(1); var x = new List<Order>(); }
        }
        """
    )
    assert symbol(result, "Repo").kind is SymbolKind.CLASS
    assert [r.name for r in refs(result, RefKind.EXTENDS)] == ["Base"]
    assert [r.name for r in refs(result, RefKind.IMPLEMENTS)] == ["IRepo"]
    assert [r.name for r in refs(result, RefKind.INSTANTIATE)] == ["List"]
    assert [(r.name, r.receiver) for r in refs(result, RefKind.CALL)] == [("Add", "items")]
