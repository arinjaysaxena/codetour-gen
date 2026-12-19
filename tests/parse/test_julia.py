from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
module Shop
export Store, add!, total, @route

using HTTP
using .Models
import ..Util.Money
using Shop.Models: Order as O, validate
import Base: show
include("services/store.jl")

abstract type Item end
abstract type Priced{T} <: Item end

struct Order <: Priced{Int}
    id::Int
end

struct Box{T} <: Base.AbstractVector{T}
    v::T
end

mutable struct Store
    items::Vector{Order}
end

primitive type Cents 64 end

function add!(s::Store, o::Order)::Store
    push!(s.items, o)
    helper(o)
    Models.total(o)
    price = O(1)
    return s
end

total(s::Store) = sum(1)
total(s::Box{T}) where {T} = 2
_internal(x) = x

function Base.show(io::IO, o::Order) where {T}
    print(io, o)
end

Order(x) = Order(x, 1)

@route "/x" function handler(req)
    nothing
end
end
"""


def test_types_are_structs_and_abstract_types_are_traits(julia: Parse) -> None:
    result = julia(SOURCE)
    for name in ("Order", "Box", "Store", "Cents"):
        assert symbol(result, name).kind is SymbolKind.STRUCT
    assert symbol(result, "Item").kind is SymbolKind.TRAIT
    assert symbol(result, "Priced").kind is SymbolKind.TRAIT


def test_functions_in_every_form_are_symbols_and_constructors_are_not(julia: Parse) -> None:
    result = julia(SOURCE)
    functions = {s.qualified_name for s in result.symbols if s.kind is SymbolKind.FUNCTION}
    assert functions == {"add!", "total", "_internal", "show", "handler"}
    assert [s.name for s in result.symbols].count("Order") == 1  # the constructor is not a symbol


def test_methods_of_one_function_are_one_symbol(julia: Parse) -> None:
    total = symbol(julia(SOURCE), "total")
    assert (total.start_line, total.end_line) == (36, 37)
    assert total.signature == "total(s::Store) = sum(1)"


def test_a_definition_spans_its_whole_body(julia: Parse) -> None:
    result = julia(SOURCE)
    add = symbol(result, "add!")
    assert (add.start_line, add.end_line) == (28, 34)
    assert add.signature == "function add!(s::Store, o::Order)::Store"
    store = symbol(result, "Store")
    assert (store.start_line, store.end_line) == (22, 24)
    assert store.signature == "mutable struct Store"
    assert symbol(result, "Box").signature == "struct Box{T} <: Base.AbstractVector{T}"


def test_export_lists_decide_what_is_public(julia: Parse) -> None:
    result = julia(SOURCE)
    assert symbol(result, "Store").exported
    assert symbol(result, "add!").exported
    assert symbol(result, "total").exported
    assert not symbol(result, "Order").exported
    assert not symbol(result, "_internal").exported


def test_without_an_export_everything_but_underscored_names_is_public(julia: Parse) -> None:
    result = julia("struct A end\nhelper() = 1\n_hidden() = 2\n")
    assert [(s.name, s.exported) for s in result.symbols] == [
        ("A", True),
        ("helper", True),
        ("_hidden", False),
    ]


def test_imports_bind_the_last_module_component(julia: Parse) -> None:
    imports = refs(julia(SOURCE), RefKind.IMPORT)
    assert [(r.name, r.module, r.alias) for r in imports] == [
        ("HTTP", "HTTP", None),
        ("Models", "Models", None),
        ("Money", "Money", None),
        ("Order", "Models", "O"),
        ("validate", "Models", None),
        ("show", "Base", None),
        ("services/store.jl", "services/store.jl", None),
    ]


def test_inheritance_names_the_supertype(julia: Parse) -> None:
    extends = [(r.name, r.enclosing) for r in refs(julia(SOURCE), RefKind.EXTENDS)]
    assert extends == [
        ("Item", "Priced"),
        ("Priced", "Order"),
        ("AbstractVector", "Box"),
    ]


def test_calls_carry_their_receiver_and_skip_method_headers(julia: Parse) -> None:
    calls = {(r.receiver, r.name, r.enclosing) for r in refs(julia(SOURCE), RefKind.CALL)}
    assert (None, "helper", "add!") in calls
    assert ("Models", "total", "add!") in calls
    names = {c[1] for c in calls}
    assert not names & {"push!", "include", "sum", "print", "add!", "_internal"}


def test_capitalised_calls_are_instantiation(julia: Parse) -> None:
    made = [(r.name, r.enclosing) for r in refs(julia(SOURCE), RefKind.INSTANTIATE)]
    assert ("O", "add!") in made
    assert ("Order", None) in made


def test_a_macro_decorated_function_is_a_symbol(julia: Parse) -> None:
    assert symbol(julia(SOURCE), "handler").kind is SymbolKind.FUNCTION


def test_the_source_parses_without_errors(julia: Parse) -> None:
    assert not julia(SOURCE).has_syntax_errors
