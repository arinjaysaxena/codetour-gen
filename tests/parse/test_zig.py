from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
const std = @import("std");
const Order = @import("order.zig").Order;
const money = @import("util/money.zig");

pub const Store = struct {
    items: std.ArrayList(u8),
    const Self = @This();

    pub fn init(a: std.mem.Allocator) Store {
        return .{ .items = undefined };
    }

    pub fn add(self: *Store, x: u8) !void {
        try self.items.append(x);
        helper();
        _ = money.cents(1);
    }

    fn secret(self: *Store) void {
        self.add(1) catch {};
    }
};

pub const Kind = enum { a, b };
const Shape = union(enum) { circle: f32 };
const Failure = error{NotFound};
const Alias = u8;

fn helper() void {}

pub fn main() !void {
    var s = Store.init(undefined);
    try s.add(1);
    const o = Order{ .id = 1 };
    const p = orders.Order{ .id = 2 };
    std.debug.print("{}", .{o});
}

export fn run() void {}
"""


def test_containers_are_types_and_functions_inside_them_are_methods(zig: Parse) -> None:
    result = zig(SOURCE)
    assert symbol(result, "Store").kind is SymbolKind.STRUCT
    assert symbol(result, "Shape").kind is SymbolKind.STRUCT
    assert symbol(result, "Kind").kind is SymbolKind.ENUM
    assert symbol(result, "Failure").kind is SymbolKind.ENUM
    for method in ("init", "add", "secret"):
        found = symbol(result, f"Store.{method}")
        assert (found.kind, found.parent) == (SymbolKind.METHOD, "Store")
    assert symbol(result, "helper").kind is SymbolKind.FUNCTION
    assert symbol(result, "main").kind is SymbolKind.FUNCTION


def test_constants_that_are_not_containers_are_not_symbols(zig: Parse) -> None:
    names = {s.qualified_name for s in zig(SOURCE).symbols}
    assert not names & {"std", "Order", "money", "Self", "Alias"}


def test_a_declaration_spans_its_whole_body(zig: Parse) -> None:
    result = zig(SOURCE)
    store = symbol(result, "Store")
    assert (store.start_line, store.end_line) == (5, 22)
    assert store.signature == "pub const Store = struct"
    add = symbol(result, "Store.add")
    assert (add.start_line, add.end_line) == (13, 17)
    assert add.signature == "pub fn add(self: *Store, x: u8) !void"
    assert (symbol(result, "main").start_line, symbol(result, "main").end_line) == (31, 37)


def test_pub_and_export_make_a_declaration_public(zig: Parse) -> None:
    result = zig(SOURCE)
    assert symbol(result, "Store").exported
    assert symbol(result, "Store.add").exported
    assert symbol(result, "run").exported
    assert not symbol(result, "Store.secret").exported
    assert not symbol(result, "helper").exported
    assert not symbol(result, "Shape").exported


def test_imports_bind_a_file_or_one_of_its_declarations(zig: Parse) -> None:
    imports = refs(zig(SOURCE), RefKind.IMPORT)
    assert [(r.name, r.module, r.alias) for r in imports] == [
        ("std", "std", "std"),
        ("Order", "order.zig", "Order"),
        ("util/money.zig", "util/money.zig", "money"),
    ]


def test_calls_carry_their_receiver(zig: Parse) -> None:
    calls = {(r.receiver, r.name, r.enclosing) for r in refs(zig(SOURCE), RefKind.CALL)}
    assert (None, "helper", "Store.add") in calls
    assert ("self.items", "append", "Store.add") in calls
    assert ("money", "cents", "Store.add") in calls
    assert ("self", "add", "Store.secret") in calls
    assert ("Store", "init", "main") in calls
    assert ("s", "add", "main") in calls
    assert not [c for c in calls if c[1] == "import"]


def test_struct_initialisers_are_instantiation(zig: Parse) -> None:
    made = [(r.name, r.receiver, r.enclosing) for r in refs(zig(SOURCE), RefKind.INSTANTIATE)]
    assert made == [("Order", None, "main"), ("Order", "orders", "main")]


def test_the_source_parses_without_errors(zig: Parse) -> None:
    assert not zig(SOURCE).has_syntax_errors
