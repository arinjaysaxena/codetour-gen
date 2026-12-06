from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SRC = """
use std::collections::HashMap;
use crate::model::{Order, Item as Line};
use super::*;
use serde;
mod routes;
mod inline { pub fn x() {} }

pub struct Store { items: HashMap<u32, Order> }
pub enum Kind { A }
pub trait Repo: Send + Base { fn find(&self); fn all(&self) { helper(); } }
type Alias = u32;

impl Store {
    pub fn new() -> Self { Store { items: HashMap::new() } }
    fn secret(&self) { self.load(); Self::new(); }
}

impl Repo for Store { fn find(&self) {} }
impl<T> From<T> for Store { fn from(_: T) -> Self { todo() } }

#[derive(Debug)]
#[route("/health")]
pub fn health() { crate::util::ping(); }
"""


def test_definitions(rust: Parse) -> None:
    result = rust(SRC)
    assert symbol(result, "Store").kind is SymbolKind.STRUCT
    assert symbol(result, "Kind").kind is SymbolKind.ENUM
    assert symbol(result, "Repo").kind is SymbolKind.TRAIT
    assert symbol(result, "Alias").kind is SymbolKind.TYPE_ALIAS
    assert symbol(result, "health").kind is SymbolKind.FUNCTION


def test_impl_blocks_qualify_methods_by_type(rust: Parse) -> None:
    result = rust(SRC)
    assert symbol(result, "Store.new").kind is SymbolKind.METHOD
    assert symbol(result, "Store.new").parent == "Store"
    assert symbol(result, "Store.secret").kind is SymbolKind.METHOD
    assert symbol(result, "Store.from").kind is SymbolKind.METHOD


def test_trait_methods_and_provided_methods(rust: Parse) -> None:
    result = rust(SRC)
    assert symbol(result, "Repo.find").kind is SymbolKind.METHOD
    assert symbol(result, "Repo.all").kind is SymbolKind.METHOD


def test_visibility(rust: Parse) -> None:
    result = rust(SRC)
    assert symbol(result, "Store").exported
    assert symbol(result, "Store.new").exported
    assert not symbol(result, "Store.secret").exported
    assert not symbol(result, "Alias").exported
    # trait impl methods inherit the visibility of the trait
    assert symbol(result, "Store.from").exported


def test_attributes_are_decorators(rust: Parse) -> None:
    assert symbol(rust(SRC), "health").decorators == ("derive(Debug)", 'route("/health")')


def test_use_declarations(rust: Parse) -> None:
    result = rust(SRC)
    imports = {(r.module, r.name, r.alias) for r in refs(result, RefKind.IMPORT)}
    assert imports == {
        ("std::collections", "HashMap", None),
        ("crate::model", "Order", None),
        ("crate::model", "Item", "Line"),
        ("super", "*", None),
        ("serde", "serde", None),
        ("routes", "routes", None),
    }


def test_calls_and_struct_literals(rust: Parse) -> None:
    result = rust(SRC)
    calls = {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)}
    assert ("load", "self", "Store.secret") in calls
    assert ("new", "Self", "Store.secret") in calls
    assert ("new", "HashMap", "Store.new") in calls
    assert ("ping", "crate::util", "health") in calls
    assert ("helper", None, "Repo.all") in calls
    inst = {(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)}
    assert inst == {("Store", "Store.new")}


def test_trait_relationships(rust: Parse) -> None:
    result = rust(SRC)
    implements = {(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)}
    assert implements == {("Repo", "Store"), ("From", "Store")}
    extends = {(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)}
    assert extends == {("Send", "Repo"), ("Base", "Repo")}
