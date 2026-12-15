from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
#include <vector>
#include "shop/order.h"

namespace shop {

class OrderService : public Base, private Audited {
public:
    OrderService(int x);
    ~OrderService();
    Order create(const Order& o);
    Order inline_one() { return Order(1); }
};

struct Point { int x; };
union Bits { int a; float b; };
enum class Color { Red };
typedef struct { int a; } Legacy;
typedef int Id;
using Alias = std::vector<int>;

Order OrderService::create(const Order& o) {
    validate();
    repo.save(o);
    p->go();
    Order local(1);
    auto heap = new Order(2);
    std::sort(a, b);
    helper<int>(o);
    return o;
}

OrderService::OrderService(int x) {}
OrderService::~OrderService() {}
Order* Repo::find(int id) { return nullptr; }
Order& Repo::ref() { static Order o; return o; }
static int helper(int a) { return a; }

}  // namespace shop

int add(int a, int b);
class Fwd;
int main(int argc, char** argv) { return 0; }
"""


def test_type_definitions_need_a_body(cpp: Parse) -> None:
    result = cpp(SOURCE)
    assert symbol(result, "OrderService").kind is SymbolKind.CLASS
    assert symbol(result, "Point").kind is SymbolKind.STRUCT
    assert symbol(result, "Bits").kind is SymbolKind.STRUCT
    assert symbol(result, "Color").kind is SymbolKind.ENUM
    assert symbol(result, "Legacy").kind is SymbolKind.STRUCT
    assert symbol(result, "Id").kind is SymbolKind.TYPE_ALIAS
    assert symbol(result, "Alias").kind is SymbolKind.TYPE_ALIAS
    names = [s.qualified_name for s in result.symbols]
    assert "Fwd" not in names
    assert "add" not in names  # a prototype is not a definition


def test_methods_inside_and_outside_the_class_body(cpp: Parse) -> None:
    result = cpp(SOURCE)
    assert symbol(result, "OrderService.inline_one").kind is SymbolKind.METHOD
    assert symbol(result, "OrderService.~OrderService").parent == "OrderService"
    create = symbol(result, "OrderService.create")
    assert create.kind is SymbolKind.METHOD
    assert create.parent == "OrderService"
    assert create.signature == "Order OrderService::create(const Order& o)"
    assert symbol(result, "Repo.find").kind is SymbolKind.METHOD
    assert symbol(result, "Repo.ref").kind is SymbolKind.METHOD
    assert symbol(result, "main").kind is SymbolKind.FUNCTION


def test_static_functions_are_not_exported(cpp: Parse) -> None:
    result = cpp(SOURCE)
    assert not symbol(result, "helper").exported
    assert symbol(result, "main").exported


def test_includes_are_wildcard_imports(cpp: Parse) -> None:
    includes = refs(cpp(SOURCE), RefKind.IMPORT)
    assert [(r.module, r.name) for r in includes] == [("<vector>", "*"), ("shop/order.h", "*")]


def test_calls_with_and_without_receivers(cpp: Parse) -> None:
    calls = {(r.name, r.receiver) for r in refs(cpp(SOURCE), RefKind.CALL)}
    assert {
        ("validate", None),
        ("save", "repo"),
        ("go", "p"),
        ("sort", "std"),
        ("helper", None),
    } <= calls


def test_instantiation_by_new_and_by_declaration(cpp: Parse) -> None:
    created = {(r.name, r.enclosing) for r in refs(cpp(SOURCE), RefKind.INSTANTIATE)}
    assert ("Order", "OrderService.create") in created


def test_base_classes_are_extends(cpp: Parse) -> None:
    bases = {(r.name, r.enclosing) for r in refs(cpp(SOURCE), RefKind.EXTENDS)}
    assert bases == {("Base", "OrderService"), ("Audited", "OrderService")}


def test_c_code_parses_with_the_same_grammar(cpp: Parse) -> None:
    result = cpp(
        """\
        #include <stdio.h>
        typedef struct node { int v; } node_t;
        static void *alloc(size_t n) { return malloc(n); }
        int main(void) { alloc(1); return 0; }
        """
    )
    assert symbol(result, "node").kind is SymbolKind.STRUCT
    assert not symbol(result, "alloc").exported
    assert {r.name for r in refs(result, RefKind.CALL)} == {"malloc", "alloc"}
    assert not result.has_syntax_errors


def test_a_syntax_error_is_reported_not_raised(cpp: Parse) -> None:
    assert cpp("class Broken { void f( }").has_syntax_errors
