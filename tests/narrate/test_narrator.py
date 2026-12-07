from __future__ import annotations

import json
from pathlib import Path
from textwrap import dedent

import pytest

from codetour.narrate import (
    ChatError,
    OpenAICompatClient,
    check_sentences,
    ground,
    narrate_tour,
    parse_reply,
    template_narration,
    vocabulary,
)
from codetour.narrate.narrator import ModelNarration
from codetour.pipeline import Analysis, analyse, build_tour
from codetour.plan import Tour

SHOP = {
    "app/db.py": "class OrderRepo:\n    def save(self, order):\n        return order\n\n\nrepo = OrderRepo()\n",
    "app/checkout.py": dedent(
        """
        from app.db import repo


        class Checkout:
            def place(self, customer, items):
                if not items:
                    raise ValueError("empty")
                return repo.save((customer, items))
        """
    ),
    "app/cli.py": dedent(
        """
        from app.checkout import Checkout


        def run_order(customer):
            checkout = Checkout()
            return checkout.place(customer, [1, 2])


        if __name__ == "__main__":
            run_order("ada")
        """
    ),
}


class FakeClient:
    """Replies from a script, one entry per call; an Exception entry is raised."""

    def __init__(self, replies: list[str | Exception]) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        reply = (
            self.replies.pop(0)
            if self.replies
            else json.dumps({"summary": "`run_order` starts it."})
        )
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture(scope="module")
def analysis(tmp_path_factory: pytest.TempPathFactory) -> Analysis:
    root: Path = tmp_path_factory.mktemp("narr")
    for rel, text in SHOP.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return analyse(root, use_git=False, workers=1)


@pytest.fixture(scope="module")
def planned(analysis: Analysis) -> Tour:
    return build_tour(analysis)


def reply(summary: str, notes: list[str] | None = None) -> str:
    return json.dumps({"summary": summary, "watch_out": notes or []})


class TestParseReply:
    def test_plain_json(self) -> None:
        parsed = parse_reply(reply("It does things.", ["careful"]))
        assert parsed.summary == "It does things."
        assert parsed.watch_out == ["careful"]

    def test_json_inside_a_code_fence_with_prose(self) -> None:
        text = 'Sure!\n```json\n{"summary": "Fine."}\n```\nHope that helps.'
        assert parse_reply(text).summary == "Fine."

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("no json here", "no JSON object"),
            ("{broken", "no JSON object"),
            ("{'summary': 1}", "not valid JSON"),
            ('{"watch_out": []}', "summary"),
            ('{"summary": ""}', "summary"),
            ('{"summary": 5}', "summary"),
        ],
    )
    def test_invalid_replies_say_why(self, text: str, message: str) -> None:
        with pytest.raises(ValueError, match=message):
            parse_reply(text)


class TestGround:
    KNOWN = frozenset({"Checkout", "place", "run_order"})

    def test_keeps_grounded_text(self) -> None:
        out = ground(ModelNarration(summary="`Checkout.place` runs."), self.KNOWN)
        assert out is not None
        assert out.source == "model"
        assert out.removed == ()

    def test_removes_sentences_with_invented_names_and_records_them(self) -> None:
        text = "`Checkout` starts it. `Mailer.send` emails the user. It ends."
        notes = ["`Cache.get` may be stale", "careful"]
        out = ground(ModelNarration(summary=text, watch_out=notes), self.KNOWN)
        assert out is not None
        assert out.summary == "`Checkout` starts it. It ends."
        assert out.watch_out == ("careful",)
        assert out.removed == ("Cache", "Mailer", "get", "send")

    def test_nothing_left_means_no_narration(self) -> None:
        assert ground(ModelNarration(summary="`Mailer.send` emails the user."), self.KNOWN) is None

    def test_caps_sentences_and_notes(self) -> None:
        summary = " ".join(f"Sentence {n}." for n in range(9))
        notes = [f"note {n}" for n in range(6)]
        out = ground(ModelNarration(summary=summary, watch_out=notes), self.KNOWN)
        assert out is not None
        assert out.summary.count(".") == 4
        assert len(out.watch_out) == 3


class TestTemplates:
    def test_every_stop_gets_a_deterministic_template_without_a_model(
        self, analysis: Analysis, planned: Tour
    ) -> None:
        tour, report = narrate_tour(planned, analysis.code, analysis.read)
        assert report.model_stops == 0
        assert report.template_stops == len(tour.stops)
        assert all(s.narration and s.narration.source == "template" for s in tour.stops)
        assert all(c.summary and c.summary.summary for c in tour.chapters)
        again, _ = narrate_tour(planned, analysis.code, analysis.read)
        assert again.model_dump_json() == tour.model_dump_json()

    def test_template_text_is_made_of_graph_facts_and_passes_the_identifier_check(
        self, analysis: Analysis, planned: Tour
    ) -> None:
        tour, _ = narrate_tour(planned, analysis.code, analysis.read)
        known = vocabulary(analysis.code.table)
        for stop in tour.stops:
            assert stop.narration is not None
            parts = [stop.narration.summary, *stop.narration.watch_out]
            assert check_sentences(parts, known).removed == ()
        place = next(s for s in tour.stops if s.name == "Checkout.place")
        assert place.narration is not None
        assert "`run_order`" in place.narration.summary
        assert "`OrderRepo.save`" in place.narration.summary

    def test_trimmed_stops_say_so(self, planned: Tour) -> None:
        first = planned.stops[0]
        stop = first.model_copy(update={"end_line": first.end_line + 40})
        assert any("lines are shown" in n for n in template_narration(stop).watch_out)

    def test_many_callers_are_flagged(self, planned: Tour) -> None:
        stop = planned.stops[0].model_copy(update={"n_callers": 5})
        assert any("5 places" in n for n in template_narration(stop).watch_out)


class TestModelNarration:
    def test_valid_model_replies_are_used_and_chained_through_summaries(
        self, analysis: Analysis, planned: Tour
    ) -> None:
        replies = [reply(f"`run_order` is stop {n}.", ["mind the order"]) for n in range(1, 9)]
        client = FakeClient(list(replies))
        tour, report = narrate_tour(planned, analysis.code, analysis.read, client)
        assert report.model_stops == len(tour.stops)
        assert all(s.narration and s.narration.source == "model" for s in tour.stops)
        assert "`run_order` is stop 1." in client.calls[1][1]
        assert "(this is the first stop)" in client.calls[0][1]

    def test_prompts_contain_only_grounded_context(self, analysis: Analysis, planned: Tour) -> None:
        client = FakeClient([])
        narrate_tour(planned, analysis.code, analysis.read, client)
        place_prompt = next(u for _, u in client.calls if ": Checkout.place (" in u)
        assert "def place(self, customer, items)" in place_prompt
        assert "raise ValueError" in place_prompt
        assert "Called by (signatures):\n  - run_order: def run_order(customer)" in place_prompt
        assert "Calls (signatures):" in place_prompt
        assert "Repository:" in place_prompt
        assert "ONLY the context" in client.calls[0][0]

    def test_invented_identifiers_are_removed_and_reported(
        self, analysis: Analysis, planned: Tour
    ) -> None:
        bad = reply("`run_order` begins. `StripeClient.charge` bills the card.")
        client = FakeClient([bad] * 8)
        tour, report = narrate_tour(planned, analysis.code, analysis.read, client)
        assert report.flagged
        for stop in tour.stops:
            assert stop.narration is not None
            assert "StripeClient" not in stop.narration.summary
            assert "StripeClient" in stop.narration.removed

    def test_a_reply_that_is_all_invention_falls_back_to_the_template(
        self, analysis: Analysis, planned: Tour
    ) -> None:
        client = FakeClient([reply("`StripeClient.charge` bills the card.")] * 8)
        tour, report = narrate_tour(planned, analysis.code, analysis.read, client)
        assert report.template_stops == len(tour.stops)
        assert any("unknown identifier" in p for p in report.problems)

    def test_invalid_json_is_retried_once_with_the_error(
        self, analysis: Analysis, planned: Tour
    ) -> None:
        client = FakeClient(["I think it is nice", reply("`run_order` starts it.")])
        tour, report = narrate_tour(planned, analysis.code, analysis.read, client)
        first = tour.stops[0].narration
        assert first is not None
        assert first.source == "model"
        assert "rejected" in client.calls[1][1]
        assert report.problems[0].startswith("invalid reply")

    def test_two_invalid_replies_fall_back_for_that_stop_only(
        self, analysis: Analysis, planned: Tour
    ) -> None:
        client = FakeClient(["nope", "still nope"])
        tour, _ = narrate_tour(planned, analysis.code, analysis.read, client)
        sources = [s.narration.source for s in tour.stops if s.narration]
        assert sources[0] == "template"
        assert set(sources[1:]) == {"model"}

    def test_an_unreachable_model_is_given_up_on_after_two_failures(
        self, analysis: Analysis, planned: Tour
    ) -> None:
        client = FakeClient([ChatError("connection refused")] * 10)
        tour, report = narrate_tour(planned, analysis.code, analysis.read, client)
        assert len(client.calls) == 2
        assert report.model_disabled == "connection refused"
        assert report.template_stops == len(tour.stops)
        assert all(s.narration for s in tour.stops)


class TestClientConfiguration:
    def test_no_model_means_no_client(self) -> None:
        assert OpenAICompatClient.from_env({}) is None

    def test_environment_and_flags(self) -> None:
        env = {
            "CODETOUR_MODEL": "m1",
            "CODETOUR_BASE_URL": "http://host:1/v1/",
            "CODETOUR_API_KEY": "k",
        }
        assert OpenAICompatClient.from_env(env) == OpenAICompatClient("http://host:1/v1", "m1", "k")
        override = OpenAICompatClient.from_env(env, model="m2", base_url="http://other/v1")
        assert override is not None
        assert (override.model, override.base_url) == ("m2", "http://other/v1")

    def test_defaults_to_local_ollama(self) -> None:
        client = OpenAICompatClient.from_env({}, model="llama")
        assert client is not None
        assert client.base_url == "http://localhost:11434/v1"

    def test_unreachable_endpoint_raises_chat_error(self) -> None:
        client = OpenAICompatClient("http://127.0.0.1:1/v1", "m", timeout=2)
        with pytest.raises(ChatError, match="failed"):
            client.complete("s", "u")
