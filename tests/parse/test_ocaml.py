from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
open Shop.Models
include Helpers
module U = Util
module Store = struct
  let save o = Hashtbl.replace tbl o.id o
  let _hidden x = x
end
module type S = sig val f : int -> int end

type order = { id : int; total : float }
type status = Pending | Paid of int
type 'a box = 'a list
type shape = Models.shape = Circle | Square

class virtual shape_base = object
  method virtual area : float
end

class circle r = object
  inherit shape_base
  method area = r *. r
end

exception Not_found_order of string

let limit = 10

let rec total (o : order) : float =
  helper o +. Models.compute o

and helper o = Order.make o.id

let handler = fun x -> x |> normalise |> U.trim
let place o = ignore (new circle 1.0); Circle 2 |> Some |> ignore; Models.Circle 3
let () = print_endline (string_of_int (total o))
"""


def test_types_are_structs_enums_and_aliases(ocaml: Parse) -> None:
    result = ocaml(SOURCE)
    assert symbol(result, "order").kind is SymbolKind.STRUCT
    assert symbol(result, "status").kind is SymbolKind.ENUM
    assert symbol(result, "shape").kind is SymbolKind.ENUM
    assert symbol(result, "box").kind is SymbolKind.TYPE_ALIAS


def test_a_module_with_a_body_qualifies_its_functions(ocaml: Parse) -> None:
    result = ocaml(SOURCE)
    assert symbol(result, "Store").kind is SymbolKind.CLASS
    assert symbol(result, "Store.save").kind is SymbolKind.METHOD
    assert symbol(result, "S").kind is SymbolKind.TRAIT
    assert not any(s.name == "U" for s in result.symbols)  # an alias is no definition


def test_classes_and_methods(ocaml: Parse) -> None:
    result = ocaml(SOURCE)
    assert symbol(result, "circle").kind is SymbolKind.CLASS
    assert symbol(result, "circle.area").kind is SymbolKind.METHOD
    assert symbol(result, "shape_base").kind is SymbolKind.CLASS


def test_only_lets_with_parameters_or_a_function_value_are_symbols(ocaml: Parse) -> None:
    functions = {s.qualified_name for s in ocaml(SOURCE).symbols if s.kind is SymbolKind.FUNCTION}
    assert functions == {"total", "helper", "handler", "place"}


def test_and_bindings_are_separate_symbols_with_their_own_range(ocaml: Parse) -> None:
    result = ocaml(SOURCE)
    total, helper = symbol(result, "total"), symbol(result, "helper")
    assert (total.start_line, total.end_line) == (28, 29)
    assert (helper.start_line, helper.end_line) == (31, 31)
    assert total.signature == "total (o : order) : float ="


def test_underscored_names_are_not_exported(ocaml: Parse) -> None:
    result = ocaml(SOURCE)
    assert symbol(result, "Store.save").exported
    assert not symbol(result, "Store._hidden").exported


def test_imports_bind_the_last_component_and_qualified_names_are_dependencies(
    ocaml: Parse,
) -> None:
    imports = {(r.name, r.module, r.alias) for r in refs(ocaml(SOURCE), RefKind.IMPORT)}
    assert ("Models", "Models", None) in imports  # open Shop.Models
    assert ("Helpers", "Helpers", None) in imports  # include
    assert ("Util", "Util", "U") in imports  # module U = Util
    assert ("Models", "Models", "Models") in imports  # Models.compute, qualified only
    assert ("Order", "Order", "Order") in imports
    assert ("U", "U", "U") in imports


def test_inherit_is_inheritance(ocaml: Parse) -> None:
    assert [(r.name, r.enclosing) for r in refs(ocaml(SOURCE), RefKind.EXTENDS)] == [
        ("shape_base", "circle")
    ]


def test_calls_carry_the_last_module_component_as_receiver(ocaml: Parse) -> None:
    calls = {(r.receiver, r.name, r.enclosing) for r in refs(ocaml(SOURCE), RefKind.CALL)}
    assert (None, "helper", "total") in calls
    assert ("Models", "compute", "total") in calls
    assert ("Order", "make", "helper") in calls
    # the right-hand side of a pipeline is called
    assert (None, "normalise", "handler") in calls
    assert ("U", "trim", "handler") in calls
    names = {c[1] for c in calls}
    assert not names & {"ignore", "print_endline", "string_of_int", "replace"}


def test_constructors_and_new_are_instantiation(ocaml: Parse) -> None:
    made = {(r.receiver, r.name) for r in refs(ocaml(SOURCE), RefKind.INSTANTIATE)}
    assert made == {(None, "circle"), (None, "Circle"), ("Models", "Circle")}  # not Some


def test_standard_library_calls_are_not_references(ocaml: Parse) -> None:
    result = ocaml('let f xs = List.map string_of_int xs |> String.concat ","\n')
    assert refs(result, RefKind.CALL) == []


def test_the_source_parses_without_errors(ocaml: Parse) -> None:
    assert not ocaml(SOURCE).has_syntax_errors
