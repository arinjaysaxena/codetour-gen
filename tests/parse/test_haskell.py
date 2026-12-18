from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
module Shop.Models.Order
  ( Order (..)
  , Priced (..)
  , mkOrder
  ) where

import qualified Data.Map as M
import Shop.Util.Money (formatCents, Money (..))
import Shop.Hidden hiding (secret)
import Shop.Plain

class (Eq a, Show a) => Priced a where
  price :: a -> Int
  describe :: a -> String
  describe x = formatCents (price x)

data Order = Order { orderId :: Int } deriving Show

data Shape = Circle Int | Square Int

newtype Wrapper = Wrapper Int

type Alias = Int

instance Priced Order where
  price = orderId

instance Priced (Maybe a) where
  price _ = 0

instance Show Wrapper where
  show (Wrapper n) = "w" ++ show n

mkOrder :: Int -> Order
mkOrder 0 = Order 0
mkOrder n = build n
  where
    build k = Order { orderId = M.findWithDefault k k table }
    table = M.empty

helper :: Int -> Int
helper x = x

main :: IO ()
main = print (helper 1)
"""


def test_types_classes_and_aliases(haskell: Parse) -> None:
    result = haskell(SOURCE)
    assert symbol(result, "Order").kind is SymbolKind.STRUCT
    assert symbol(result, "Shape").kind is SymbolKind.STRUCT
    assert symbol(result, "Wrapper").kind is SymbolKind.STRUCT
    assert symbol(result, "Alias").kind is SymbolKind.TYPE_ALIAS
    assert symbol(result, "Priced").kind is SymbolKind.TRAIT


def test_class_members_and_instance_methods_are_methods(haskell: Parse) -> None:
    result = haskell(SOURCE)
    for name in ("Priced.price", "Priced.describe", "Order.price", "Maybe.price", "Wrapper.show"):
        found = symbol(result, name)
        assert found.kind is SymbolKind.METHOD, name
        assert found.parent == name.split(".")[0]


def test_clauses_of_one_function_are_one_symbol(haskell: Parse) -> None:
    result = haskell(SOURCE)
    make = symbol(result, "mkOrder")
    assert make.kind is SymbolKind.FUNCTION
    assert (make.start_line, make.end_line) == (35, 39)
    # a class default and its signature are one method; where-bound helpers are not symbols
    describe = symbol(result, "Priced.describe")
    assert (describe.start_line, describe.end_line) == (14, 15)
    names = {s.qualified_name for s in result.symbols}
    assert not names & {"build", "table", "mkOrder.build"}


def test_declarations_span_their_body(haskell: Parse) -> None:
    order = symbol(haskell(SOURCE), "Order")
    assert (order.start_line, order.end_line) == (17, 17)
    assert order.signature == "data Order = Order { orderId :: Int } deriving Show"


def test_the_export_list_decides_what_is_public(haskell: Parse) -> None:
    result = haskell(SOURCE)
    assert symbol(result, "Order").exported
    assert symbol(result, "mkOrder").exported
    assert symbol(result, "Priced.price").exported  # through ``Priced (..)``
    assert symbol(result, "Order.price").exported  # instance methods are always visible
    assert not symbol(result, "helper").exported
    assert not symbol(result, "Shape").exported


def test_without_an_export_list_everything_is_public(haskell: Parse) -> None:
    result = haskell("module Main where\nmain :: IO ()\nmain = pure ()\n")
    assert symbol(result, "main").exported
    assert haskell("main = pure ()\n").symbols[0].exported


def test_imports_bind_the_module_and_the_names_it_lists(haskell: Parse) -> None:
    imports = [(r.name, r.module, r.alias) for r in refs(haskell(SOURCE), RefKind.IMPORT)]
    assert ("Data.Map", "Data.Map", "M") in imports
    # an import list offers only the names it lists, so the module is its own qualifier
    assert ("Shop.Util.Money", "Shop.Util.Money", "Shop.Util.Money") in imports
    assert ("formatCents", "Shop.Util.Money", None) in imports
    assert ("Money", "Shop.Util.Money", None) in imports
    assert ("Shop.Plain", "Shop.Plain", None) in imports
    # a ``hiding`` list names what is left out, so it binds nothing
    assert ("Shop.Hidden", "Shop.Hidden", None) in imports
    assert "secret" not in {name for name, _, _ in imports}


def test_calls_carry_their_qualifier(haskell: Parse) -> None:
    calls = {(r.receiver, r.name, r.enclosing) for r in refs(haskell(SOURCE), RefKind.CALL)}
    assert (None, "build", "mkOrder") in calls
    assert ("M", "findWithDefault", "mkOrder") in calls
    assert (None, "formatCents", "Priced.describe") in calls
    assert (None, "helper", "main") in calls


def test_constructors_in_expressions_instantiate_but_patterns_do_not(haskell: Parse) -> None:
    result = haskell(SOURCE)
    made = [(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)]
    assert made.count(("Order", "mkOrder")) == 2  # ``Order 0`` and ``Order { ... }``
    # ``show (Wrapper n)`` destructures a value
    assert ("Wrapper", "Wrapper.show") not in made


def test_classes_extend_their_superclasses_and_instances_implement_the_class(
    haskell: Parse,
) -> None:
    result = haskell(SOURCE)
    assert sorted((r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)) == [
        ("Eq", "Priced"),
        ("Show", "Priced"),
    ]
    implements = [(r.name, r.enclosing) for r in refs(result, RefKind.IMPLEMENTS)]
    assert ("Priced", "Order") in implements
    assert ("Priced", "Maybe") in implements
    assert ("Show", "Wrapper") in implements


def test_the_source_parses_without_errors(haskell: Parse) -> None:
    assert not haskell(SOURCE).has_syntax_errors
