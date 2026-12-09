from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.pipeline import Analysis, analyse, build_question_tour, tell_tour
from codetour.plan import ChapterKind, Depth, QuestionError, question_terms
from tests.plan.test_planner import SHOP, write

runner = CliRunner()
FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"


@pytest.fixture(scope="module")
def shop(tmp_path_factory: pytest.TempPathFactory) -> Analysis:
    root = tmp_path_factory.mktemp("shop-question")
    write(root, SHOP)
    return analyse(root, use_git=False, workers=1)


class TestQuestionTerms:
    def test_drops_question_words_and_stems(self) -> None:
        assert question_terms("How does checkout work?") == ["checkout"]
        assert question_terms("how are orders saved and totals computed") == [
            "order",
            "sav",
            "total",
            "comput",
        ]

    def test_splits_identifiers_and_keeps_order_without_duplicates(self) -> None:
        assert question_terms("OrderRepo order repo") == ["order", "repo"]

    def test_nothing_searchable(self) -> None:
        assert question_terms("how does it work?") == []


class TestQuestionTour:
    def test_matches_lead_and_are_tagged_with_the_words_they_matched(self, shop: Analysis) -> None:
        tour = build_question_tour(shop, "How does checkout work?")
        stops = tour.stops
        assert stops[0].path == "app/cli.py" or stops[0].name.startswith("Checkout")
        matched = [s for s in stops if s.role.startswith("match")]
        assert {s.name for s in matched} >= {"Checkout", "Checkout.place"}
        assert all("checkout" in s.role for s in matched)

    def test_related_code_is_pulled_in_through_the_graph(self, shop: Analysis) -> None:
        names = {s.name for s in build_question_tour(shop, "How does checkout work?").stops}
        assert {"total_for", "Order"} <= names
        related = [
            s for s in build_question_tour(shop, "checkout").stops if s.role.startswith("related")
        ]
        assert related
        assert all("connected to" in s.role for s in related)

    def test_callers_come_before_what_they_call(self, shop: Analysis) -> None:
        names = [s.name for s in build_question_tour(shop, "checkout").stops]
        assert names.index("run_order") < names.index("Checkout.place") < names.index("total_for")

    def test_entry_points_form_the_first_chapter(self) -> None:
        analysis = analyse(FIXTURES / "fastapi-service", use_git=False, workers=1)
        tour = build_question_tour(analysis, "how are orders placed?")
        first = tour.chapters[0]
        assert first.kind is ChapterKind.ENTRY
        assert {s.name for s in first.stops} == {"create_order", "read_order"}
        assert all(s.entry is not None for s in first.stops)
        assert "how are orders placed?" in first.title
        assert [c.kind for c in tour.chapters[1:]] == [ChapterKind.FLOW]
        assert tour.stops[len(first.stops)].entry is None

    def test_stops_are_numbered_and_linked_consistently(self, shop: Analysis) -> None:
        tour = build_question_tour(shop, "checkout")
        assert [s.number for s in tour.stops] == list(range(1, len(tour.stops) + 1))
        assert tour.stats.stops == len(tour.stops)

    def test_never_includes_tests(self, shop: Analysis) -> None:
        tour = build_question_tour(shop, "checkout place", Depth.DEEP)
        assert not any(s.path.startswith("tests/") for s in tour.stops)

    def test_depth_limits_the_length(self, shop: Analysis) -> None:
        quick = build_question_tour(shop, "checkout order total", Depth.QUICK)
        deep = build_question_tour(shop, "checkout order total", Depth.DEEP)
        assert len(quick.stops) <= 8
        assert len(quick.stops) <= len(deep.stops)

    def test_is_deterministic(self, shop: Analysis) -> None:
        a = build_question_tour(shop, "How does checkout work?")
        b = build_question_tour(shop, "How does checkout work?")
        assert a.model_dump_json() == b.model_dump_json()

    def test_narration_uses_question_wording_and_keeps_the_chapter_summary(
        self, shop: Analysis
    ) -> None:
        tour, report = tell_tour(shop, question="checkout")
        assert not report.problems
        first = tour.stops[0]
        assert first.narration is not None
        assert tour.chapters[0].summary is not None
        assert "checkout" in tour.chapters[0].summary.summary
        flow = next(c for c in tour.chapters if c.kind is ChapterKind.FLOW)
        assert flow.summary is not None
        assert "callers first" in flow.summary.summary
        matched = next(s for s in tour.stops if s.role.startswith("match"))
        assert matched.narration is not None
        assert "matches your question" in matched.narration.summary

    def test_unrelated_question_is_an_error_naming_the_words(self, shop: Analysis) -> None:
        with pytest.raises(QuestionError, match="zeppelin"):
            build_question_tour(shop, "how do zeppelins fly?")

    def test_a_question_without_content_words_is_an_error(self, shop: Analysis) -> None:
        with pytest.raises(QuestionError, match="no searchable words"):
            build_question_tour(shop, "how does it work?")


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("shop-cli")
    write(root, SHOP)
    return root


class TestQuestionCli:
    def test_json_answers_the_question(self, repo: Path) -> None:
        result = runner.invoke(
            app, ["json", str(repo), "-q", "how does checkout work?", "--no-cache"]
        )
        assert result.exit_code == 0, result.output
        assert "Checkout.place" in result.output
        assert "match · checkout" in result.output

    def test_an_unanswerable_question_exits_1_without_a_traceback(self, repo: Path) -> None:
        result = runner.invoke(app, ["json", str(repo), "--question", "zeppelin", "--no-cache"])
        assert result.exit_code == 1
        assert "nothing in the code matches 'zeppelin'" in result.output
        assert "Traceback" not in result.output

    def test_export_accepts_a_question(self, repo: Path, tmp_path: Path) -> None:
        result = runner.invoke(
            app, ["export", str(repo), "-q", "checkout", "-o", str(tmp_path), "--no-cache"]
        )
        assert result.exit_code == 0, result.output
        assert (tmp_path / "overview.tour").is_file()
