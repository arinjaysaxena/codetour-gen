from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
local json = require("lib.json")
require "lib.setup"
local Base = require("lib.base")

local M = {}
local Order = {}
Order.__index = Order
local Child = setmetatable({}, { __index = Order })
local Item = Base:extend()
local settings = { debug = true }

function M.create(a)
  return Order.new(a)
end

function Order.new(a)
  local o = setmetatable({}, Order)
  o.helper = {}
  return o
end

function Order:total()
  self:log("x")
  return table.concat({}, ",")
end

local function helper(x)
  return x
end

M.run = function(a)
  helper(a)
  json.encode(a)
  print(a)
end

local handler = function() end
function love.load() end
return M
"""


def test_tables_made_at_the_top_level_are_classes(lua: Parse) -> None:
    result = lua(SOURCE)
    for name in ("M", "Order", "Child", "Item"):
        assert symbol(result, name).kind is SymbolKind.CLASS
    assert symbol(result, "M").exported
    # not tables made empty, and not tables created inside functions
    assert all(s.name not in ("settings", "o") for s in result.symbols)


def test_functions_are_methods_of_the_table_that_holds_them(lua: Parse) -> None:
    result = lua(SOURCE)
    create = symbol(result, "M.create")
    assert (create.kind, create.parent, create.exported) == (SymbolKind.METHOD, "M", True)
    assert symbol(result, "Order.new").kind is SymbolKind.METHOD
    assert symbol(result, "Order.total").signature == "function Order:total()"
    assert symbol(result, "M.run").kind is SymbolKind.METHOD
    assert symbol(result, "love.load").parent == "love"


def test_local_functions_are_not_exported(lua: Parse) -> None:
    result = lua(SOURCE)
    helper = symbol(result, "helper")
    assert (helper.kind, helper.parent, helper.exported) == (SymbolKind.FUNCTION, None, False)
    assert not symbol(result, "handler").exported
    assert symbol(result, "love.load").exported


def test_symbol_ranges_cover_the_whole_definition(lua: Parse) -> None:
    result = lua(SOURCE)
    assert (symbol(result, "M.create").start_line, symbol(result, "M.create").end_line) == (12, 14)
    assert symbol(result, "Order.total").end_line == 25


def test_require_binds_the_module_to_its_local_name(lua: Parse) -> None:
    imports = refs(lua(SOURCE), RefKind.IMPORT)
    assert [(r.module, r.alias) for r in imports] == [
        ("lib.json", "json"),
        ("lib.setup", None),
        ("lib.base", "Base"),
    ]
    assert [r.name for r in imports] == ["lib.json", "lib.setup", "lib.base"]


def test_calls_carry_their_receiver_and_skip_builtins(lua: Parse) -> None:
    calls = [(r.receiver, r.name, r.enclosing) for r in refs(lua(SOURCE), RefKind.CALL)]
    assert ("self", "log", "Order.total") in calls
    assert ("json", "encode", "M.run") in calls
    assert (None, "helper", "M.run") in calls
    assert ("Order", "new", "M.create") in calls
    names = {name for _, name, _ in calls}
    assert not names & {"print", "setmetatable", "require", "concat"}


def test_metatable_idioms_are_instantiation_and_inheritance(lua: Parse) -> None:
    result = lua(SOURCE)
    extends = [(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)]
    assert extends == [("Order", "Child"), ("Base", "Item")]
    inst = [(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)]
    assert ("Order", "Order.new") in inst
    assert ("Order", "M.create") in inst


def test_a_syntax_error_still_yields_the_valid_definitions(lua: Parse) -> None:
    result = lua("local M = {}\nfunction M.ok() return 1 end\nfunction M.bad( end end\n")
    assert symbol(result, "M.ok").kind is SymbolKind.METHOD
