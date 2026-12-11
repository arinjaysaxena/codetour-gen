from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
import Foundation
import struct Shop.Order
@testable import ShopKit

@main
struct App: App {
    var body: some Scene { WindowGroup { ContentView() } }
}

public protocol Repo: Sendable {
    func save(_ o: Order) throws
}

final class OrderService: BaseService, Repo {
    private let repo: Repo
    init(repo: Repo) { self.repo = repo }

    func create(_ o: Order) throws -> Order {
        let x = Order(id: 1)
        try repo.save(o)
        notify(o)
        return x
    }

    private func hidden() {}
    fileprivate func alsoHidden() {}
}

enum Status { case a, b }

actor Counter {}

extension OrderService: Auditable {
    func record() {}
}

func helper() {}
"""


def test_symbol_kinds_and_qualified_names(swift: Parse) -> None:
    result = swift(SOURCE)
    assert symbol(result, "App").kind is SymbolKind.STRUCT
    assert symbol(result, "Repo").kind is SymbolKind.INTERFACE
    assert symbol(result, "Repo.save").kind is SymbolKind.METHOD
    assert symbol(result, "OrderService").kind is SymbolKind.CLASS
    assert symbol(result, "OrderService.create").kind is SymbolKind.METHOD
    assert symbol(result, "OrderService.init").kind is SymbolKind.METHOD
    assert symbol(result, "Status").kind is SymbolKind.ENUM
    assert symbol(result, "Counter").kind is SymbolKind.CLASS
    assert symbol(result, "helper").kind is SymbolKind.FUNCTION


def test_extensions_qualify_members_without_a_symbol_of_their_own(swift: Parse) -> None:
    result = swift(SOURCE)
    assert symbol(result, "OrderService.record").parent == "OrderService"
    assert [s.name for s in result.symbols].count("OrderService") == 1


def test_visibility_and_attributes(swift: Parse) -> None:
    result = swift(SOURCE)
    assert symbol(result, "OrderService.create").exported
    assert not symbol(result, "OrderService.hidden").exported
    assert not symbol(result, "OrderService.alsoHidden").exported
    assert symbol(result, "App").decorators == ("main",)
    assert symbol(result, "OrderService.create").signature.startswith("func create(")


def test_imports_name_the_module(swift: Parse) -> None:
    imports = {r.module for r in refs(swift(SOURCE), RefKind.IMPORT)}
    assert imports == {"Foundation", "Shop.Order", "ShopKit"}


def test_calls_and_initialisers(swift: Parse) -> None:
    result = swift(SOURCE)
    assert {(r.name, r.receiver) for r in refs(result, RefKind.CALL)} == {
        ("save", "repo"),
        ("notify", None),
    }
    instantiated = {(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)}
    assert ("Order", "OrderService.create") in instantiated


def test_inheritance_and_conformance(swift: Parse) -> None:
    result = swift(SOURCE)
    implements = {(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)}
    assert ("BaseService", "OrderService") in implements
    assert ("Repo", "OrderService") in implements
    assert ("Auditable", "OrderService") in implements
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)] == [("Sendable", "Repo")]


def test_a_syntax_error_is_reported_not_raised(swift: Parse) -> None:
    assert swift("struct Broken { func x( }").has_syntax_errors
