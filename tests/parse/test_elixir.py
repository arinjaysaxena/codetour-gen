from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """
defmodule Shop.Orders do
  @moduledoc "Orders."
  @behaviour Shop.Store

  use GenServer
  import Ecto.Query
  require Logger
  alias Shop.Repo
  alias Shop.{Order, Item}
  alias Shop.Store.Memory, as: Mem

  @spec create(map()) :: {:ok, Order.t()}
  def create(attrs) when is_map(attrs) do
    Repo.insert(%Order{})
    validate(attrs)
  end

  def create(_other), do: {:error, :invalid}

  defp validate(attrs), do: Mem.check(attrs)
  def ping, do: :pong
  defmacro audit(expr), do: expr

  defmodule Line do
    def total(line), do: line
  end
end

defprotocol Printable do
  def render(value)
end

defimpl Printable, for: Shop.Order do
  def render(order), do: order
end
"""


def test_modules_protocols_and_impls(elixir: Parse) -> None:
    result = elixir(SOURCE)
    assert symbol(result, "Orders").kind is SymbolKind.CLASS
    assert symbol(result, "Orders.Line").kind is SymbolKind.CLASS
    assert symbol(result, "Printable").kind is SymbolKind.TRAIT
    assert symbol(result, "Printable.Order").kind is SymbolKind.CLASS
    assert symbol(result, "Printable.Order.render").parent == "Printable.Order"


def test_a_module_is_named_by_its_last_segment(elixir: Parse) -> None:
    assert symbol(elixir(SOURCE), "Orders").name == "Orders"


def test_functions_become_methods_of_their_module(elixir: Parse) -> None:
    result = elixir(SOURCE)
    create = symbol(result, "Orders.create")
    assert create.kind is SymbolKind.METHOD
    assert create.parent == "Orders"
    assert create.signature == "def create(attrs) when is_map(attrs) do"
    assert symbol(result, "Orders.ping").exported
    assert symbol(result, "Orders.audit").exported
    assert symbol(result, "Orders.Line.total").parent == "Orders.Line"


def test_private_functions_are_not_exported(elixir: Parse) -> None:
    assert not symbol(elixir(SOURCE), "Orders.validate").exported


def test_clauses_fold_into_one_symbol_that_spans_them(elixir: Parse) -> None:
    result = elixir(SOURCE)
    assert [s.qualified_name for s in result.symbols].count("Orders.create") == 1
    create = symbol(result, "Orders.create")
    assert (create.start_line, create.end_line) == (14, 19)


def test_references_in_every_clause_belong_to_the_function(elixir: Parse) -> None:
    result = elixir(
        """
        defmodule A do
          def run(:a), do: B.one()
          def run(:b), do: B.two()
        end
        """
    )
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.CALL)} == {
        ("one", "A.run"),
        ("two", "A.run"),
    }


def test_imports_split_the_module_from_the_name(elixir: Parse) -> None:
    imports = {(r.module, r.name, r.alias) for r in refs(elixir(SOURCE), RefKind.IMPORT)}
    assert ("Shop", "Repo", None) in imports
    assert ("Shop", "Order", None) in imports
    assert ("Shop", "Item", None) in imports
    assert ("Shop.Store", "Memory", "Mem") in imports
    assert ("Ecto", "Query", None) in imports
    assert (None, "GenServer", None) in imports
    assert (None, "Logger", None) in imports


def test_calls_carry_the_alias_of_their_module_as_receiver(elixir: Parse) -> None:
    calls = {(r.receiver, r.name) for r in refs(elixir(SOURCE), RefKind.CALL)}
    assert ("Repo", "insert") in calls
    assert (None, "validate") in calls
    assert ("Mem", "check") in calls


def test_a_function_header_is_not_a_call(elixir: Parse) -> None:
    names = {r.name for r in refs(elixir(SOURCE), RefKind.CALL)}
    assert "create" not in names  # ``def create(attrs)`` declares, it does not call
    assert "is_map" not in names  # guards are Kernel
    assert not names & {"def", "defmodule", "use", "alias"}


def test_module_attributes_are_not_calls(elixir: Parse) -> None:
    names = {r.name for r in refs(elixir(SOURCE), RefKind.CALL)}
    assert not names & {"spec", "moduledoc", "behaviour"}


def test_struct_literals_instantiate(elixir: Parse) -> None:
    assert [r.name for r in refs(elixir(SOURCE), RefKind.INSTANTIATE)] == ["Order"]


def test_behaviours_are_implemented_interfaces(elixir: Parse) -> None:
    implemented = refs(elixir(SOURCE), RefKind.IMPLEMENTS)
    assert [(r.name, r.enclosing) for r in implemented] == [("Store", "Orders")]


def test_pipes_and_erlang_modules_are_calls(elixir: Parse) -> None:
    result = elixir(
        """
        defmodule A do
          def run(x), do: x |> Orders.create() |> :ets.insert(:t)
        end
        """
    )
    assert {(r.receiver, r.name) for r in refs(result, RefKind.CALL)} == {
        ("Orders", "create"),
        (":ets", "insert"),
    }


def test_syntax_errors_are_flagged(elixir: Parse) -> None:
    assert elixir("defmodule A do\n  def x(\nend\n").has_syntax_errors
