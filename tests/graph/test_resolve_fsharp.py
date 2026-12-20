from __future__ import annotations

from codetour.graph import Confidence, EdgeKind
from codetour.graph.models import ResolveStatus

from .conftest import MakeRepo
from .test_build import graph_of, link

FILES = {
    "src/Model.fs": "namespace Shop\n\ntype Order = { Id: int }\n\ntype Status = Pending | Paid\n",
    "src/Store.fs": (
        "namespace Shop\n\n"
        "type OrderStore() =\n"
        "    member _.Save(o: Order) = o\n"
        "    member _.Load(id: int) = id\n"
    ),
    "src/Money.fs": "module Shop.Money\n\nlet format (x: decimal) = string x\n\nlet vat x = x\n",
    "src/Other/Money.fs": "module Legacy.Money\n\nlet format x = x\n",
    "src/Service.fs": (
        "module Shop.Service\n\n"
        "open System\n"
        "open Shop\n"
        "open Shop.Money\n"
        "open Newtonsoft.Json\n"
        "open Shop.Missing\n\n"
        "module Util =\n"
        "    let twice x = x * 2\n\n"
        "open Util\n\n"
        "let place (o: Order) = twice (vat 1) |> format\n"
        "let ship (s: OrderStore) o = s.Save o\n"
    ),
    "app/Report.fs": (
        "namespace Shop\n\n"
        "open Legacy.Money\n\n"
        "module Report =\n"
        "    let run (o: Order) = Money.vat 2\n"
    ),
}


def test_open_resolves_by_what_files_declare_not_by_where_they_live(make_repo: MakeRepo) -> None:
    repo = make_repo(FILES)
    money = repo.of("src/Service.fs", "Shop.Money")
    assert money.targets == ("src/Money.fs",)
    assert (money.confidence, money.is_module) == (Confidence.HIGH, True)


def test_a_namespace_opens_every_file_that_declares_it(make_repo: MakeRepo) -> None:
    namespace = make_repo(FILES).of("src/Service.fs", "Shop")
    assert namespace.targets == ("app/Report.fs", "src/Model.fs", "src/Store.fs")
    assert namespace.confidence is Confidence.HIGH


def test_a_module_declared_inside_the_file_is_bound_as_a_symbol(make_repo: MakeRepo) -> None:
    util = make_repo(FILES).of("src/Service.fs", "Util")
    assert (util.targets, util.symbol, util.confidence) == (
        ("src/Service.fs",),
        "Util",
        Confidence.HIGH,
    )


def test_dotnet_and_package_namespaces_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(FILES)
    for name in ("System", "Newtonsoft.Json", "Shop.Missing"):
        assert repo.of("src/Service.fs", name).status is ResolveStatus.EXTERNAL


def test_a_bare_qualifier_matches_the_one_module_that_ends_with_it(make_repo: MakeRepo) -> None:
    repo = make_repo({k: v for k, v in FILES.items() if k != "src/Other/Money.fs"})
    qualifier = repo.of("app/Report.fs", "Money", "Money")
    assert qualifier.targets == ("src/Money.fs",)
    assert qualifier.confidence is Confidence.MEDIUM


def test_two_modules_with_the_same_ending_are_reported_not_guessed(make_repo: MakeRepo) -> None:
    ambiguous = make_repo(FILES).of("app/Report.fs", "Money", "Money")
    assert ambiguous.status is ResolveStatus.UNRESOLVED


def test_of_two_modules_with_the_same_ending_the_one_beside_the_importer_wins(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(
        {
            "a/Money.fs": "module Shop.Money\nlet f x = x\n",
            "b/Money.fs": "module Legacy.Money\nlet f x = x\n",
            "b/Use.fs": "module Use\nlet g x = Money.f x\n",
        }
    )
    assert repo.of("b/Use.fs", "Money", "Money").targets == ("b/Money.fs",)


def test_a_file_named_after_the_module_is_found_when_no_declaration_says_so(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo({"lib/Helpers.fs": "let f x = x\n", "App.fs": "open Helpers\nlet g = f 1\n"})
    found = repo.of("App.fs", "Helpers")
    assert (found.targets, found.confidence) == (("lib/Helpers.fs",), Confidence.MEDIUM)


def test_a_namespace_laid_out_as_a_folder_is_found_by_directory(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {"Domain/A.fs": "let f x = x\n", "Domain/B.fs": "let g x = x\n", "App.fs": "open Domain\n"}
    )
    found = repo.of("App.fs", "Domain")
    assert found.targets == ("Domain/A.fs", "Domain/B.fs")
    assert found.note == "namespace by directory"


def test_a_file_never_opens_itself(make_repo: MakeRepo) -> None:
    repo = make_repo({"A.fs": "module A\nopen A\nlet f x = x\n"})
    assert repo.of("A.fs", "A").status is ResolveStatus.EXTERNAL


def test_names_of_opened_modules_and_namespaces_are_called_by_their_plain_names(
    make_repo: MakeRepo,
) -> None:
    g = graph_of(make_repo, FILES)
    assert link(g, EdgeKind.CALL, "src/Service.fs::place", "src/Money.fs::vat") is not None
    assert link(g, EdgeKind.CALL, "src/Service.fs::place", "src/Money.fs::format") is not None
    assert link(g, EdgeKind.CALL, "src/Service.fs::place", "src/Service.fs::Util.twice") is None


def test_files_of_one_namespace_see_each_other_without_an_open(make_repo: MakeRepo) -> None:
    g = graph_of(
        make_repo,
        {
            "A.fs": "namespace Shop\n\nmodule Tools =\n    let x = 1\n\nlet helper n = n\n",
            "B.fs": "module Shop.B\n\nlet f n = helper n\n",
            "C.fs": "namespace Other\n\nlet helper n = n + 1\n",
            "D.fs": "namespace Other\n\nlet g n = helper n\n",
        },
    )
    assert link(g, EdgeKind.CALL, "B.fs::f", "A.fs::helper") is not None
    assert link(g, EdgeKind.CALL, "D.fs::g", "C.fs::helper") is not None
    assert link(g, EdgeKind.CALL, "D.fs::g", "A.fs::helper") is None
    assert link(g, EdgeKind.IMPORT, "B.fs", "A.fs") is None  # no import was written
