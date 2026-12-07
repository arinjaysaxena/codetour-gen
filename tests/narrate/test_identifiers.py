from __future__ import annotations

import pytest

from codetour.graph import SymbolTable
from codetour.narrate import check_sentences, identifiers_in, vocabulary
from codetour.narrate.identifiers import split_sentences
from codetour.parse import parse_source
from codetour.scan.languages import Language

SOURCE = b"""
class OrderService:
    def place(self, customer):
        return self.repo.save(customer)


def total_for(items):
    return sum(items)
"""


@pytest.fixture
def known() -> frozenset[str]:
    parse = parse_source(SOURCE, Language.PYTHON).model_copy(update={"path": "app/checkout.py"})
    return vocabulary(SymbolTable([parse]))


class TestIdentifiersIn:
    def test_backticked_spans_are_all_tokens(self) -> None:
        assert identifiers_in("Call `OrderService.place` with `GET /orders`.") == {
            "OrderService",
            "place",
            "GET",
            "orders",
        }

    def test_unquoted_code_words_are_found_but_plain_words_are_not(self) -> None:
        found = identifiers_in(
            "The total_for helper and placeOrder() feed the OrderService, then Order.save runs."
        )
        assert {"total_for", "placeOrder", "OrderService", "Order", "save"} <= found
        assert not ({"The", "helper", "feed", "then", "runs"} & found)

    def test_ordinary_capitalised_words_are_not_identifiers(self) -> None:
        assert identifiers_in("Python and Redis are mentioned. Start here.") == set()

    def test_empty(self) -> None:
        assert identifiers_in("") == set()


class TestChecking:
    def test_known_names_pass(self, known: frozenset[str]) -> None:
        checked = check_sentences(["`OrderService.place` calls `total_for`."], known)
        assert checked.removed == ()
        assert len(checked.sentences) == 1

    def test_invented_names_remove_their_sentence_and_are_reported(
        self, known: frozenset[str]
    ) -> None:
        text = "`OrderService` takes the order. It then calls `PaymentGateway.charge` to bill it. Done."
        checked = check_sentences(split_sentences(text), known)
        assert checked.sentences == ("`OrderService` takes the order.", "Done.")
        assert checked.removed == ("PaymentGateway", "charge")

    def test_file_names_and_local_code_are_grounded(self) -> None:
        parse = parse_source(SOURCE, Language.PYTHON).model_copy(update={"path": "app/checkout.py"})
        vocab = vocabulary(SymbolTable([parse]), extra_text="raise ValueError('empty')")
        checked = check_sentences(["`app/checkout.py` raises `ValueError`."], vocab)
        assert checked.removed == ()

    def test_split_sentences(self) -> None:
        assert split_sentences("One. Two! Three?  Four") == ["One.", "Two!", "Three?", "Four"]
