from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
namespace Shop.Domain

open System
open Shop.Util

[<RequireQualifiedAccess>]
type Status =
    | Pending
    | Paid of amount: decimal

type Order = { Id: int; Total: decimal }
type Color = Red = 0 | Green = 1
type Id = int -> string

type IStore =
    abstract Get : int -> Order option
    abstract Save : Order -> unit

type BaseSvc() =
    member x.Name = "b"

type MemStore() =
    inherit BaseSvc()
    let items = Dictionary<int, Order>()
    static member Create() = MemStore()
    member private this.Hidden() = 1
    member val Count = 0 with get, set
    interface IStore with
        member _.Get id = None
        member _.Save o = Util.double 2 |> ignore
    override this.ToString() = this.Hidden() |> string

exception Oops of string

module Util =
    let double x = x * 2
    let limit = 10
    let private secret y = y
    let twice : int -> int = fun n -> n * 2
    module Inner =
        let f () = Util.double 3

[<EntryPoint>]
let main argv =
    let local x = x + 1
    let o = Order.Create(1)
    let s = new MemStore()
    Money.format 3 |> Util.double |> ignore
    helper 3 |> printfn "%d"
    store.Get 1 |> ignore
    items[0] <- 1
    0
"""


def test_types_are_structs_enums_interfaces_and_classes(fsharp: Parse) -> None:
    result = fsharp(SOURCE)
    assert symbol(result, "Order").kind is SymbolKind.STRUCT
    assert symbol(result, "Status").kind is SymbolKind.ENUM
    assert symbol(result, "Color").kind is SymbolKind.ENUM
    assert symbol(result, "Id").kind is SymbolKind.TYPE_ALIAS
    assert symbol(result, "IStore").kind is SymbolKind.INTERFACE
    assert symbol(result, "BaseSvc").kind is SymbolKind.CLASS
    assert symbol(result, "MemStore").kind is SymbolKind.CLASS
    assert symbol(result, "Oops").kind is SymbolKind.CLASS


def test_members_belong_to_their_type_and_interface_slots_to_the_interface(fsharp: Parse) -> None:
    result = fsharp(SOURCE)
    for name in ("BaseSvc.Name", "MemStore.Create", "MemStore.Count", "MemStore.ToString"):
        assert symbol(result, name).kind is SymbolKind.METHOD
    assert symbol(result, "IStore.Get").signature == "abstract Get : int -> Order option"
    assert symbol(result, "MemStore.Get").parent == "MemStore"  # ``interface IStore with``


def test_modules_with_a_body_qualify_their_functions_but_the_file_module_does_not(
    fsharp: Parse,
) -> None:
    result = fsharp(SOURCE)
    assert symbol(result, "Util").kind is SymbolKind.CLASS
    assert symbol(result, "Util.double").kind is SymbolKind.METHOD
    assert symbol(result, "Util.Inner.f").signature == "let f () ="
    assert symbol(result, "main").kind is SymbolKind.FUNCTION
    assert symbol(result, "main").parent is None
    assert result.declares == ("Shop.Domain",)


def test_values_are_symbols_only_when_they_are_lambdas(fsharp: Parse) -> None:
    result = fsharp(SOURCE)
    assert symbol(result, "Util.twice").kind is SymbolKind.METHOD
    names = {s.qualified_name for s in result.symbols}
    assert "Util.limit" not in names  # a plain value
    assert not any(n.endswith("local") for n in names)  # a ``let`` inside a function


def test_access_modifiers_and_underscores_decide_what_is_exported(fsharp: Parse) -> None:
    result = fsharp(SOURCE)
    assert not symbol(result, "Util.secret").exported
    assert not symbol(result, "MemStore.Hidden").exported
    assert symbol(result, "MemStore.Create").exported
    private = fsharp("module M\ntype private P = { A: int }\nlet _skip x = x\nlet inline g x = x\n")
    assert not symbol(private, "P").exported
    assert not symbol(private, "_skip").exported
    assert symbol(private, "g").exported


def test_attributes_are_decorators(fsharp: Parse) -> None:
    result = fsharp(SOURCE)
    assert symbol(result, "main").decorators == ("EntryPoint",)
    assert symbol(result, "Status").decorators == ("RequireQualifiedAccess",)
    assert symbol(result, "Order").decorators == ()


def test_a_file_declares_its_namespace_or_module(fsharp: Parse) -> None:
    assert fsharp("module Shop.Money\nlet f x = x\n").declares == ("Shop.Money",)
    assert fsharp("namespace Shop\ntype A = { X: int }\n").declares == ("Shop",)
    assert fsharp("let f x = x\n").declares == ()


def test_open_is_an_import_of_the_full_module_path(fsharp: Parse) -> None:
    opens = refs(fsharp(SOURCE), RefKind.IMPORT)
    assert [(r.module, r.alias) for r in opens if r.alias is None] == [
        ("System", None),
        ("Shop.Util", None),
    ]


def test_a_qualifier_is_its_own_alias_and_the_core_library_is_left_out(fsharp: Parse) -> None:
    imports = refs(fsharp(SOURCE), RefKind.IMPORT)
    assert {r.module for r in imports if r.alias} == {"Util", "Order", "Money"}
    plain = fsharp('module M\nlet f xs = List.map g xs |> Seq.toList |> String.concat ","\n')
    assert [r for r in plain.references if r.kind is RefKind.IMPORT] == []


def test_calls_pipelines_and_instantiations(fsharp: Parse) -> None:
    result = fsharp(SOURCE)
    calls = {(r.name, r.receiver) for r in refs(result, RefKind.CALL)}
    assert {
        ("Create", "Order"),
        ("format", "Money"),
        ("double", "Util"),  # also through ``|>``
        ("helper", None),
        ("Get", "store"),
        ("Hidden", "this"),
    } <= calls
    assert not any(n in {"printfn", "ignore", "string"} for n, _ in calls)
    assert {r.name for r in refs(result, RefKind.INSTANTIATE)} >= {"MemStore"}


def test_indexing_is_not_a_call(fsharp: Parse) -> None:
    calls = {r.name for r in refs(fsharp(SOURCE), RefKind.CALL)}
    assert "items" not in calls
    spaced = fsharp("module M\nlet f xs = g [1; 2]\n")
    assert {r.name for r in refs(spaced, RefKind.CALL)} == {"g"}


def test_inheritance_and_interfaces(fsharp: Parse) -> None:
    result = fsharp(SOURCE)
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)] == [
        ("BaseSvc", "MemStore")
    ]
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)] == [
        ("IStore", "MemStore")
    ]


def test_a_call_belongs_to_the_function_that_makes_it(fsharp: Parse) -> None:
    result = fsharp(SOURCE)
    helper = next(r for r in refs(result, RefKind.CALL) if r.name == "helper")
    assert helper.enclosing == "main"
    assert not result.has_syntax_errors
