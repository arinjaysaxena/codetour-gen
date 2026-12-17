from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
import 'dart:io';
import 'package:shop/models/order.dart' as o;
import 'util.dart' show money;
export 'src/api.dart';
part 'order.g.dart';

abstract class Order extends Base with Auditable implements Payable {
  final int id;

  Order(this.id);

  Order.named(int id) : this(id);

  factory Order.make() => Order(1);

  int _total() {
    return helper(id);
  }

  @override
  Future<void> save() async {
    final repo = Repo();
    repo.put(this);
    super.save();
    this.log();
    a.b().c();
    cache?.drop();
  }

  static int get count => 3;

  set label(String v) {
    _label = v;
  }

  bool operator ==(Object other) => true;

  void describe();
}

mixin Auditable on Base {
  void audit() {}
}

enum Color { red, green }

extension Pretty on String {
  String pretty() => this;
}

class Alias = Base with Auditable;

typedef Callback = void Function(int);

void main() {
  runApp(MyApp());
  final x = Order.make();
  final y = new Order(2);
  final z = const Order(3);
  print(x);
}

int helper(int a) => a;

String get name => 'x';
"""


def test_types_functions_and_members_are_symbols(dart: Parse) -> None:
    result = dart(SOURCE)
    assert symbol(result, "Order").kind is SymbolKind.CLASS
    assert symbol(result, "Auditable").kind is SymbolKind.TRAIT
    assert symbol(result, "Color").kind is SymbolKind.ENUM
    assert symbol(result, "Pretty").kind is SymbolKind.CLASS
    assert symbol(result, "Alias").kind is SymbolKind.CLASS
    assert symbol(result, "Callback").kind is SymbolKind.TYPE_ALIAS
    assert symbol(result, "main").kind is SymbolKind.FUNCTION
    assert symbol(result, "helper").kind is SymbolKind.FUNCTION
    assert symbol(result, "name").kind is SymbolKind.FUNCTION
    for member in ("save", "_total", "count", "label", "==", "describe", "make", "named"):
        found = symbol(result, f"Order.{member}")
        assert (found.kind, found.parent) == (SymbolKind.METHOD, "Order")
    assert symbol(result, "Order.Order").kind is SymbolKind.METHOD  # the unnamed constructor
    assert symbol(result, "Auditable.audit").kind is SymbolKind.METHOD
    assert symbol(result, "Pretty.pretty").kind is SymbolKind.METHOD


def test_a_method_spans_its_signature_and_its_body(dart: Parse) -> None:
    result = dart(SOURCE)
    save = symbol(result, "Order.save")
    assert (save.start_line, save.end_line) == (21, 28)
    assert save.signature == "Future<void> save()"
    assert (symbol(result, "Order._total").start_line, symbol(result, "Order._total").end_line) == (
        16,
        18,
    )
    assert symbol(result, "Order").end_line == 39
    assert (symbol(result, "main").start_line, symbol(result, "main").end_line) == (55, 61)
    assert symbol(result, "Order.describe").end_line == symbol(result, "Order.describe").start_line


def test_a_leading_underscore_is_private_and_annotations_are_decorators(dart: Parse) -> None:
    result = dart(SOURCE)
    assert not symbol(result, "Order._total").exported
    assert symbol(result, "Order.save").exported
    assert symbol(result, "Order.save").decorators == ("override",)
    assert symbol(result, "Order._total").decorators == ()


def test_imports_exports_and_parts_name_files(dart: Parse) -> None:
    imports = refs(dart(SOURCE), RefKind.IMPORT)
    assert [(r.module, r.alias) for r in imports] == [
        ("dart:io", None),
        ("package:shop/models/order.dart", "o"),
        ("util.dart", None),
        ("src/api.dart", None),
        ("order.g.dart", None),
    ]


def test_calls_carry_their_receiver_and_chained_calls_are_dropped(dart: Parse) -> None:
    calls = [(r.receiver, r.name, r.enclosing) for r in refs(dart(SOURCE), RefKind.CALL)]
    assert (None, "helper", "Order._total") in calls
    assert ("repo", "put", "Order.save") in calls
    assert ("super", "save", "Order.save") in calls
    assert ("this", "log", "Order.save") in calls
    assert ("a", "b", "Order.save") in calls
    assert ("cache", "drop", "Order.save") in calls
    assert ("Order", "make", "main") in calls
    assert not [c for c in calls if c[1] == "c"]  # a.b().c(): the receiver of c is unknown
    assert not [c for c in calls if c[1] in ("print", "runApp")]


def test_constructors_are_instantiation(dart: Parse) -> None:
    result = dart(SOURCE)
    inst = {(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)}
    assert ("Repo", "Order.save") in inst  # a bare ``Repo()``
    assert ("Order", "main") in inst  # ``new Order(2)`` and ``const Order(3)``
    assert ("MyApp", "main") in inst
    assert ("Order", "Order.make") in inst


def test_inheritance_mixins_and_interfaces(dart: Parse) -> None:
    result = dart(SOURCE)
    extends = [(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)]
    assert ("Base", "Order") in extends
    assert ("Base", "Auditable") in extends  # ``mixin Auditable on Base``
    assert ("Base", "Alias") in extends
    implements = [(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)]
    assert ("Auditable", "Order") in implements
    assert ("Payable", "Order") in implements
    assert ("Auditable", "Alias") in implements


def test_a_syntax_error_still_yields_the_valid_definitions(dart: Parse) -> None:
    result = dart("class A {\n  void ok() {}\n}\nint fine() => 1;\nvoid bad( {\n")
    assert symbol(result, "A.ok").kind is SymbolKind.METHOD
    assert symbol(result, "fine").kind is SymbolKind.FUNCTION
    assert result.has_syntax_errors
