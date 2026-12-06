from __future__ import annotations

from codetour.parse import RefKind, SymbolKind, parse_file
from codetour.scan.languages import Language
from tests.parse.conftest import Parse, refs, symbol


def test_definition_kinds_and_export_flags(ts: Parse) -> None:
    result = ts(
        """
        export class Cart {}
        class Hidden {}
        export interface Priced { price(): number }
        export enum Status { Open }
        export type Id = string;
        export function build() {}
        export const make = (n: number) => n;
        abstract class Base {}
        """
    )
    expected = {
        "Cart": (SymbolKind.CLASS, True),
        "Hidden": (SymbolKind.CLASS, False),
        "Priced": (SymbolKind.INTERFACE, True),
        "Status": (SymbolKind.ENUM, True),
        "Id": (SymbolKind.TYPE_ALIAS, True),
        "build": (SymbolKind.FUNCTION, True),
        "make": (SymbolKind.FUNCTION, True),
        "Base": (SymbolKind.CLASS, False),
    }
    for name, (kind, exported) in expected.items():
        s = symbol(result, name)
        assert (s.kind, s.exported) == (kind, exported), name


def test_methods_and_arrow_fields_are_qualified_methods(ts: Parse) -> None:
    result = ts(
        """
        class Repo {
          find(id: string): Item { return load(id); }
          handler = () => this.find("x");
        }
        """
    )
    assert symbol(result, "Repo.find").kind is SymbolKind.METHOD
    assert symbol(result, "Repo.handler").kind is SymbolKind.METHOD
    assert symbol(result, "Repo.find").signature == "find(id: string): Item"


def test_decorators_on_class_and_method(ts: Parse) -> None:
    result = ts(
        """
        @Controller("orders")
        export class OrdersController {
          @Get(":id")
          find() {}
        }
        """
    )
    assert symbol(result, "OrdersController").decorators == ('Controller("orders")',)
    assert symbol(result, "OrdersController.find").decorators == ('Get(":id")',)


def test_import_forms(ts: Parse) -> None:
    result = ts(
        """
        import def, { a, b as c } from "./x";
        import * as ns from 'y';
        import "side";
        export { q } from "./q";
        export * from "./all";
        const m = require("mod");
        """
    )
    imports = {(r.module, r.name, r.alias) for r in refs(result, RefKind.IMPORT)}
    assert imports == {
        ("./x", "default", "def"),
        ("./x", "a", None),
        ("./x", "b", "c"),
        ("y", "*", "ns"),
        ("side", "side", None),
        ("./q", "q", None),
        ("./all", "./all", None),
        ("mod", "*", "m"),
    }


def test_require_is_not_reported_as_a_call(ts: Parse) -> None:
    result = ts('const m = require("mod");\nrun();\n')
    assert [r.name for r in refs(result, RefKind.CALL)] == ["run"]


def test_calls_instantiation_and_receivers(ts: Parse) -> None:
    result = ts(
        """
        class Svc {
          run() { this.repo.save(); helper(); new Order(); new pkg.Thing(); }
        }
        """
    )
    calls = {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)}
    assert calls == {("save", "this.repo", "Svc.run"), ("helper", None, "Svc.run")}
    inst = {(r.name, r.receiver) for r in refs(result, RefKind.INSTANTIATE)}
    assert inst == {("Order", None), ("Thing", "pkg")}


def test_inheritance_references(ts: Parse) -> None:
    result = ts(
        """
        class A extends B implements I, J {}
        class C extends ns.Base<T> {}
        interface K extends L {}
        """
    )
    extends = {(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)}
    assert extends == {("B", "A"), ("Base", "C"), ("L", "K")}
    implements = {(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)}
    assert implements == {("I", "A"), ("J", "A")}


def test_tsx_grammar_is_chosen_by_extension() -> None:
    source = b"export function App() { return <div onClick={go()}>x</div>; }\n"
    result = parse_file("src/App.tsx", source, Language.TYPESCRIPT)
    assert not result.has_syntax_errors
    assert [r.name for r in refs(result, RefKind.CALL)] == ["go"]


def test_javascript_classes_functions_and_inheritance(js: Parse) -> None:
    result = js(
        """
        class A extends mod.B { m() { new X(); y(); } }
        const f = function () {};
        const g = () => 1;
        function h() {}
        import { z } from "./z";
        const fs = require("fs");
        """
    )
    assert symbol(result, "A").kind is SymbolKind.CLASS
    assert symbol(result, "A.m").kind is SymbolKind.METHOD
    for name in ("f", "g", "h"):
        assert symbol(result, name).kind is SymbolKind.FUNCTION
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)} == {("B", "A")}
    assert {r.name for r in refs(result, RefKind.INSTANTIATE)} == {"X"}
    imports = {(r.module, r.name, r.alias) for r in refs(result, RefKind.IMPORT)}
    assert imports == {("./z", "z", None), ("fs", "*", "fs")}
