from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pytest

from codetour.pipeline import Analysis, analyse, build_tour
from codetour.plan import BUDGETS, ChapterKind, Depth, Tour, is_infrastructure

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"
ORDER = [ChapterKind.ENTRY, ChapterKind.FLOW, ChapterKind.DOMAIN, ChapterKind.INFRASTRUCTURE]


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(dedent(text), encoding="utf-8")


SHOP = {
    "README.md": "# Shop\n\nThe `Checkout` service is the heart of the shop.\n",
    "app/__init__.py": "",
    "app/db.py": """
        class OrderRepo:
            def save(self, order):
                return order


        repo = OrderRepo()
    """,
    "app/models.py": """
        class Order:
            def __init__(self, customer, total):
                self.customer = customer
                self.total = total
    """,
    "app/pricing.py": """
        def total_for(items):
            return sum(items)
    """,
    "app/checkout.py": """
        from app.db import repo
        from app.models import Order
        from app.pricing import total_for


        class Checkout:
            def place(self, customer, items):
                total = total_for(items)
                order = Order(customer, total)
                return repo.save(order)
    """,
    "app/cli.py": """
        from app.checkout import Checkout


        def run_order(customer):
            checkout = Checkout()
            checkout.place(customer, [1, 2])


        if __name__ == "__main__":
            run_order("ada")
    """,
    "tests/test_checkout.py": """
        from app.checkout import Checkout


        def test_place():
            Checkout().place("a", [1])
    """,
}


@pytest.fixture(scope="module")
def shop(tmp_path_factory: pytest.TempPathFactory) -> Analysis:
    root = tmp_path_factory.mktemp("shop")
    write(root, SHOP)
    return analyse(root, use_git=False, workers=1)


def names(tour: Tour, kind: ChapterKind) -> list[str]:
    return [s.name for c in tour.chapters if c.kind is kind for s in c.stops]


class TestInfrastructureRule:
    @pytest.mark.parametrize(
        ("path", "name", "expected"),
        [
            ("app/db.py", "connect", True),
            ("app/orders.py", "OrderRepository", True),
            ("src/main/java/OrderRepo.java", "save", True),
            ("internal/store/memory.go", "Memory", True),
            ("src/config/settings.ts", "load", True),
            ("app/checkout.py", "Checkout", False),
            ("app/models.py", "Order", False),
            ("app/restore.py", "Restore", False),
        ],
    )
    def test_classification(self, path: str, name: str, expected: bool) -> None:
        assert is_infrastructure(path, name) is expected


class TestShopTour:
    def test_chapters_follow_the_story_order(self, shop: Analysis) -> None:
        tour = build_tour(shop)
        kinds = [c.kind for c in tour.chapters]
        assert kinds == sorted(kinds, key=ORDER.index)
        assert kinds[0] is ChapterKind.ENTRY

    def test_the_entry_chapter_starts_at_the_program_entry(self, shop: Analysis) -> None:
        tour = build_tour(shop)
        first = tour.chapters[0].stops[0]
        assert first.path == "app/cli.py"
        assert first.entry is not None
        assert first.entry.kind.value == "program"

    def test_the_flow_follows_calls_from_the_entry_towards_the_domain(self, shop: Analysis) -> None:
        tour = build_tour(shop)
        flow = [s for c in tour.chapters if c.kind is ChapterKind.FLOW for s in c.stops]
        assert [s.name for s in flow] == ["run_order", "Checkout.place", "total_for"]
        assert all(s.link_from_previous is not None for s in flow)
        assert [s.link_from_previous.kind.value for s in flow if s.link_from_previous] == [
            "call"
        ] * 3
        assert all(s.role.startswith("flow step") for s in flow)

    def test_the_flow_stops_before_infrastructure(self, shop: Analysis) -> None:
        tour = build_tour(shop)
        assert "OrderRepo.save" not in names(tour, ChapterKind.FLOW)

    def test_infrastructure_lands_in_its_own_chapter(self, shop: Analysis) -> None:
        tour = build_tour(shop)
        assert "OrderRepo" in names(tour, ChapterKind.INFRASTRUCTURE)

    def test_tests_never_appear(self, shop: Analysis) -> None:
        tour = build_tour(shop, Depth.DEEP)
        assert not any(s.path.startswith("tests/") for s in tour.stops)

    def test_a_class_is_not_told_again_after_its_method(self, shop: Analysis) -> None:
        tour = build_tour(shop, Depth.DEEP)
        all_names = [s.name for s in tour.stops]
        if "Checkout.place" in all_names:
            assert "Checkout" not in all_names

    def test_stops_are_numbered_from_one_without_gaps_and_unique(self, shop: Analysis) -> None:
        tour = build_tour(shop, Depth.DEEP)
        assert [s.number for s in tour.stops] == list(range(1, len(tour.stops) + 1))
        ids = [s.symbol_id for s in tour.stops if s.symbol_id]
        assert len(ids) == len(set(ids))
        assert tour.stats.stops == len(tour.stops)

    def test_neighbours_ground_the_stop_in_the_graph(self, shop: Analysis) -> None:
        tour = build_tour(shop, Depth.DEEP)
        place = next(s for s in tour.stops if s.name == "Checkout.place")
        assert [n.name for n in place.callers] == ["run_order"]
        assert {"total_for", "Order"} <= {n.name for n in place.callees}
        assert all(n.signature for n in place.callees)

    def test_the_tour_is_deterministic(self, shop: Analysis) -> None:
        first = build_tour(shop).model_dump_json()
        assert build_tour(shop).model_dump_json() == first

    def test_json_round_trips(self, shop: Analysis) -> None:
        tour = build_tour(shop)
        assert Tour.model_validate_json(tour.model_dump_json()) == tour
        assert tour.schema_version == 1


class TestDepth:
    def test_deeper_tours_are_never_shorter(self, shop: Analysis) -> None:
        sizes = [len(build_tour(shop, d).stops) for d in (Depth.QUICK, Depth.STANDARD, Depth.DEEP)]
        assert sizes == sorted(sizes)

    def test_every_depth_respects_its_budget(self, shop: Analysis) -> None:
        for depth, budget in BUDGETS.items():
            assert len(build_tour(shop, depth).stops) <= budget.total <= 25

    def test_the_line_cap_shrinks_with_depth(self) -> None:
        caps = [BUDGETS[d].cap for d in (Depth.QUICK, Depth.STANDARD, Depth.DEEP)]
        assert caps == sorted(caps)

    def test_a_long_function_is_trimmed_to_the_cap(self, tmp_path: Path) -> None:
        lines = "\n".join(f"    value_{i} = {i}" for i in range(80))
        write(
            tmp_path,
            {
                "app.py": f"def big():\n{lines}\n    return value_79\n\n\nif __name__ == '__main__':\n    big()\n"
            },
        )
        tour = build_tour(analyse(tmp_path, use_git=False, workers=1), Depth.QUICK)
        stop = next(s for s in tour.stops if s.name == "big")
        assert sum(s.length for s in stop.shown) <= BUDGETS[Depth.QUICK].cap
        assert stop.shown[0].start == stop.start_line
        assert stop.end_line - stop.start_line > BUDGETS[Depth.QUICK].cap


class TestEdgeCases:
    def test_an_empty_repository_gives_an_empty_tour(self, tmp_path: Path) -> None:
        tour = build_tour(analyse(tmp_path, use_git=False, workers=1))
        assert tour.chapters == ()
        assert tour.stats.stops == 0

    def test_a_module_level_entry_becomes_a_file_stop(self, tmp_path: Path) -> None:
        write(
            tmp_path,
            {
                "script.py": "import sys\n\nprint('hi')\n\nif __name__ == '__main__':\n    print(sys.argv)\n"
            },
        )
        tour = build_tour(analyse(tmp_path, use_git=False, workers=1))
        stop = tour.stops[0]
        assert stop.kind == "file"
        assert stop.symbol_id is None
        assert stop.entry is not None
        assert stop.shown[0].start >= 1
        assert "__main__" in stop.signature

    def test_a_repository_without_entry_points_still_gets_a_domain_story(
        self, tmp_path: Path
    ) -> None:
        write(tmp_path, {"lib.py": "class Thing:\n    def go(self):\n        return 1\n"})
        tour = build_tour(analyse(tmp_path, use_git=False, workers=1))
        assert [c.kind for c in tour.chapters] == [ChapterKind.DOMAIN]


@pytest.mark.parametrize("name", sorted(p.name for p in FIXTURES.iterdir() if p.is_dir()))
class TestFixtureTours:
    def tour(self, name: str) -> Tour:
        return build_tour(analyse(FIXTURES / name, use_git=False, workers=1))

    def test_structure_invariants(self, name: str) -> None:
        tour = self.tour(name)
        kinds = [c.kind for c in tour.chapters]
        assert kinds[0] is ChapterKind.ENTRY
        assert kinds == sorted(kinds, key=ORDER.index)
        assert 5 <= len(tour.stops) <= 25
        assert [s.number for s in tour.stops] == list(range(1, len(tour.stops) + 1))
        ids = [s.symbol_id for s in tour.stops if s.symbol_id]
        assert len(ids) == len(set(ids))

    def test_shown_lines_lie_inside_the_definition_and_the_cap(self, name: str) -> None:
        tour = self.tour(name)
        cap = BUDGETS[tour.depth].cap
        for stop in tour.stops:
            assert sum(s.length for s in stop.shown) <= max(
                cap, stop.end_line - stop.start_line + 1
            )
            for s in stop.shown:
                assert stop.start_line <= s.start <= s.end <= stop.end_line

    def test_every_stop_exists_in_the_repository(self, name: str) -> None:
        for stop in self.tour(name).stops:
            text = (FIXTURES / name / stop.path).read_text(encoding="utf-8").splitlines()
            assert stop.end_line <= len(text)
