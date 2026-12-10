from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
require "json"
require_relative "../models/order"

module Shop
  class OrderService < Base
    include Auditable
    extend Shop::Helpers

    def create(order)
      repo.save(order)
      notify(order)
      Order.new(1)
      Shop::Receipt.new
    end

    def self.build
      new
    end

    def ok?; true; end

    private

    def hidden; end

    private def inline_hidden; end

    public

    def visible_again; end
  end

  module Auditable
    def record; end
  end
end

class Shop::Util::Clock; end
"""


def test_symbol_kinds_and_qualified_names(ruby: Parse) -> None:
    result = ruby(SOURCE)
    assert symbol(result, "Shop").kind is SymbolKind.CLASS
    assert symbol(result, "Shop.OrderService").kind is SymbolKind.CLASS
    assert symbol(result, "Shop.OrderService.create").kind is SymbolKind.METHOD
    assert symbol(result, "Shop.OrderService.build").kind is SymbolKind.METHOD
    assert symbol(result, "Shop.OrderService.ok?").kind is SymbolKind.METHOD
    assert symbol(result, "Shop.Auditable.record").parent == "Shop.Auditable"
    assert symbol(result, "Clock").kind is SymbolKind.CLASS


def test_visibility_follows_private_protected_and_public(ruby: Parse) -> None:
    result = ruby(SOURCE)
    assert symbol(result, "Shop.OrderService.create").exported
    assert not symbol(result, "Shop.OrderService.hidden").exported
    assert not symbol(result, "Shop.OrderService.inline_hidden").exported
    assert symbol(result, "Shop.OrderService.visible_again").exported
    assert symbol(result, "Shop.OrderService.create").signature == "def create(order)"


def test_requires_record_the_keyword_used(ruby: Parse) -> None:
    imports = {(r.module, r.receiver) for r in refs(ruby(SOURCE), RefKind.IMPORT)}
    assert imports == {("json", "require"), ("../models/order", "require_relative")}


def test_calls_and_instantiation(ruby: Parse) -> None:
    result = ruby(SOURCE)
    assert {(r.name, r.receiver) for r in refs(result, RefKind.CALL)} == {
        ("save", "repo"),
        ("notify", None),
    }
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)} == {
        ("Order", "Shop.OrderService.create"),
        ("Receipt", "Shop.OrderService.create"),
    }


def test_inheritance_and_mixins(ruby: Parse) -> None:
    result = ruby(SOURCE)
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)] == [
        ("Base", "Shop.OrderService")
    ]
    assert {r.name for r in refs(result, RefKind.IMPLEMENTS)} == {"Auditable", "Helpers"}


def test_a_syntax_error_is_reported_not_raised(ruby: Parse) -> None:
    result = ruby("class Broken\n  def x(\nend\n")
    assert result.has_syntax_errors
