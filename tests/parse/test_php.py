from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = r"""<?php
namespace App\Http\Controllers;

use App\Services\OrderService;
use App\Models\{Order, Customer};
use App\Util\Helper as H;
use function App\Util\money;

#[Route('/orders')]
final class OrderController extends Controller implements Auditable, \Countable
{
    use Loggable;

    public function __construct(private OrderService $svc) {}

    #[Get('/{id}')]
    public function show(int $id): Order
    {
        $this->svc->lookup($id);
        $this->save();
        OrderService::make();
        helper($id);
        return new Order($id);
    }

    private function hidden(): void {}
}

interface Auditable extends Marker { public function record(): void; }
trait Loggable { public function log() {} }
enum Status { case Open; }
function money(int $x): int { return $x; }
"""


def test_symbol_kinds_and_qualified_names(php: Parse) -> None:
    result = php(SOURCE)
    assert symbol(result, "OrderController").kind is SymbolKind.CLASS
    assert symbol(result, "OrderController.show").kind is SymbolKind.METHOD
    assert symbol(result, "Auditable").kind is SymbolKind.INTERFACE
    assert symbol(result, "Auditable.record").kind is SymbolKind.METHOD
    assert symbol(result, "Loggable").kind is SymbolKind.TRAIT
    assert symbol(result, "Status").kind is SymbolKind.ENUM
    assert symbol(result, "money").kind is SymbolKind.FUNCTION


def test_visibility_attributes_and_signatures(php: Parse) -> None:
    result = php(SOURCE)
    assert symbol(result, "OrderController.show").exported
    assert not symbol(result, "OrderController.hidden").exported
    assert symbol(result, "OrderController").decorators == ("Route('/orders')",)
    assert symbol(result, "OrderController.show").decorators == ("Get('/{id}')",)
    assert symbol(result, "OrderController.show").signature == (
        "public function show(int $id): Order"
    )


def test_use_statements(php: Parse) -> None:
    imports = {(r.module, r.name, r.alias) for r in refs(php(SOURCE), RefKind.IMPORT)}
    assert imports == {
        ("App\\Services", "OrderService", None),
        ("App\\Models", "Order", None),
        ("App\\Models", "Customer", None),
        ("App\\Util", "Helper", "H"),
        ("App\\Util", "money", None),
    }


def test_calls_and_instantiation(php: Parse) -> None:
    result = php(SOURCE)
    assert {(r.name, r.receiver, r.enclosing) for r in refs(result, RefKind.CALL)} == {
        ("lookup", "svc", "OrderController.show"),
        ("save", "this", "OrderController.show"),
        ("make", "OrderService", "OrderController.show"),
        ("helper", None, "OrderController.show"),
    }
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)] == [
        ("Order", "OrderController.show")
    ]


def test_inheritance_and_traits(php: Parse) -> None:
    result = php(SOURCE)
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)} == {
        ("Controller", "OrderController"),
        ("Marker", "Auditable"),
    }
    assert {(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)} == {
        ("Auditable", "OrderController"),
        ("Countable", "OrderController"),
        ("Loggable", "OrderController"),
    }
