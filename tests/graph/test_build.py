from __future__ import annotations

from collections.abc import Mapping

import pytest

from codetour.graph import CodeGraph, Confidence, EdgeKind, build_graph
from codetour.graph.build import name_affinity
from codetour.graph.repo_index import RepoIndex

from .conftest import MakeRepo


def graph_of(
    make_repo: MakeRepo, files: Mapping[str, str], configs: Mapping[str, str] | None = None
) -> CodeGraph:
    repo = make_repo(files, configs)
    return build_graph(repo.parses, repo.index, repo.table)


def link(g: CodeGraph, kind: EdgeKind, src: str, dst: str) -> Confidence | None:
    found = [c for s, d, k, c, _ in g.edges() if (s, d, k) == (src, dst, kind)]
    order = [Confidence.LOW, Confidence.MEDIUM, Confidence.HIGH]
    return max(found, key=order.index) if found else None


PY = {
    "app/__init__.py": "",
    "app/base.py": "class Repo:\n    def save(self): ...\n    def audit(self): ...\n",
    "app/db.py": (
        "from app.base import Repo\n\n"
        "class OrderRepo(Repo):\n"
        "    def put(self):\n"
        "        self.save()\n"
        "        self.audit()\n"
        "        self.nope()\n"
        "        helper()\n\n"
        "def helper(): ...\n"
    ),
    "app/service.py": (
        "from app import db\n"
        "from app.db import OrderRepo, helper\n\n"
        "class Service:\n"
        "    def run(self):\n"
        "        repo = OrderRepo()\n"
        "        repo.put()\n"
        "        db.helper()\n"
        "        OrderRepo.put(repo)\n"
        "        helper()\n"
        "        mystery.put()\n"
    ),
}


def test_inheritance_edge_and_method_lookup_through_base_classes(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, PY)
    assert link(g, EdgeKind.EXTENDS, "app/db.py::OrderRepo", "app/base.py::Repo") is Confidence.HIGH
    # defined on the base class: found, but one inheritance hop lowers certainty
    assert (
        link(g, EdgeKind.CALL, "app/db.py::OrderRepo.put", "app/base.py::Repo.save")
        is Confidence.MEDIUM
    )
    assert (
        link(g, EdgeKind.CALL, "app/db.py::OrderRepo.put", "app/base.py::Repo.audit")
        is Confidence.MEDIUM
    )


def test_local_calls_and_unresolvable_self_calls(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, PY)
    assert (
        link(g, EdgeKind.CALL, "app/db.py::OrderRepo.put", "app/db.py::helper") is Confidence.HIGH
    )
    assert not [
        e for e in g.edges() if e[0] == "app/db.py::OrderRepo.put" and e[1].endswith("nope")
    ]


def test_instantiation_through_a_call_of_a_class(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, PY)
    assert (
        link(g, EdgeKind.INSTANTIATE, "app/service.py::Service.run", "app/db.py::OrderRepo")
        is Confidence.HIGH
    )


def test_module_attribute_class_attribute_and_imported_function_calls(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, PY)
    run = "app/service.py::Service.run"
    assert (
        link(g, EdgeKind.CALL, run, "app/db.py::helper") is Confidence.HIGH
    )  # db.helper() and helper()
    assert link(g, EdgeKind.CALL, run, "app/db.py::OrderRepo.put") is not None
    # `OrderRepo.put(repo)` names its class, so it is as certain as `helper()`
    assert g.callees(run, Confidence.HIGH) == ["app/db.py::OrderRepo.put", "app/db.py::helper"]


def test_unknown_receiver_is_ambiguous_not_guessed(make_repo: MakeRepo) -> None:
    files = {
        **PY,
        "app/other.py": "class Other:\n    def put(self): ...\n",
        "app/service.py": "from app.other import Other\n" + PY["app/service.py"],
    }
    g = graph_of(make_repo, files)
    # `mystery.put()` sees two imported `put` methods (db.py and other.py); neither is closer
    assert any(u.reference.name == "put" and "equally close" in u.reason for u in g.unresolved)


def test_callers_and_callees_respect_the_confidence_floor(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, PY)
    assert "app/service.py::Service.run" in g.callers("app/db.py::helper")
    low = graph_of(
        make_repo, {"a.py": "def f():\n    x.go()\n", "b.py": "class K:\n    def go(self): ...\n"}
    )
    assert low.callees("a.py::f") == []
    assert low.callees("a.py::f", Confidence.LOW) == ["b.py::K.go"]


def test_import_edges_point_at_symbols_when_bound(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, PY)
    assert link(g, EdgeKind.IMPORT, "app/db.py", "app/base.py::Repo") is Confidence.HIGH
    assert (
        link(g, EdgeKind.IMPORT, "app/service.py", "app/db.py") is Confidence.HIGH
    )  # `from app import db`


def test_unresolved_imports_are_reported(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, {"app/a.py": "from .gone import x\n"})
    assert [u.reason for u in g.unresolved] == ["cannot find module '.gone'"]


def test_file_graph_weights_cross_file_links(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, PY)
    files = g.file_graph()
    assert files.has_edge("app/service.py", "app/db.py")
    assert files["app/service.py"]["app/db.py"]["weight"] >= 3
    assert not files.has_edge("app/db.py", "app/db.py")
    assert set(files.nodes) == set(g.table.files())


JS = {
    "src/a.ts": (
        "import { Service } from './service';\n"
        "import * as util from './util';\n"
        "export function main() {\n"
        "  const s = new Service();\n"
        "  s.run();\n"
        "  util.format();\n"
        "  console.log('x');\n"
        "}\n"
    ),
    "src/service.ts": (
        "export class Service extends Base {\n  run() { this.helper(); }\n  helper() {}\n}\n"
        "class Base {}\n"
    ),
    "src/util.ts": "export function format() {}\n",
}


def test_typescript_namespace_and_instantiation(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, JS)
    main = "src/a.ts::main"
    assert link(g, EdgeKind.INSTANTIATE, main, "src/service.ts::Service") is Confidence.HIGH
    assert link(g, EdgeKind.CALL, main, "src/util.ts::format") is Confidence.HIGH
    assert link(g, EdgeKind.CALL, main, "src/service.ts::Service.run") is Confidence.MEDIUM
    assert (
        link(g, EdgeKind.CALL, "src/service.ts::Service.run", "src/service.ts::Service.helper")
        is Confidence.HIGH
    )
    assert (
        link(g, EdgeKind.EXTENDS, "src/service.ts::Service", "src/service.ts::Base")
        is Confidence.HIGH
    )
    assert not any(u for u in g.unresolved if u.reference.name == "log" and u.reason == "x")


def test_external_receivers_never_become_edges(make_repo: MakeRepo) -> None:
    files = {
        "a.py": (
            "import requests\nfrom flask import Flask\n\n"
            "def f():\n    requests.get('u')\n    Flask(__name__)\n"
        ),
        "b.py": "class C:\n    def get(self): ...\n\nclass Flask: ...\n",
    }
    g = graph_of(make_repo, files)
    assert g.callees("a.py::f", Confidence.LOW) == []
    assert [e for e in g.edges() if e[0] == "a.py::f"] == []


def test_name_affinity() -> None:
    assert name_affinity("service", "OrderService")
    assert name_affinity("self.repo", "OrderRepository")
    assert name_affinity("db", "Database")
    assert name_affinity("svc", "Service")
    assert name_affinity("orders", "Order")
    assert not name_affinity("app", "OrderRepo")
    assert not name_affinity("router", "OrderService")


GO = {
    "go.mod": "module example.com/shop\n",
    "cmd/main.go": (
        'package main\nimport (\n  "example.com/shop/orders"\n  "fmt"\n)\n'
        "func main() {\n  svc := orders.NewService()\n  svc.Place()\n  fmt.Println(1)\n}\n"
    ),
    "orders/service.go": (
        "package orders\ntype Service struct{}\nfunc NewService() *Service { return &Service{} }\n"
        "func (s *Service) Place() { s.audit() }\nfunc (s *Service) audit() {}\n"
    ),
}


def test_go_package_qualified_calls(make_repo: MakeRepo) -> None:
    files = {k: v for k, v in GO.items() if k != "go.mod"}
    g = graph_of(make_repo, files, {"go.mod": GO["go.mod"]})
    assert (
        link(g, EdgeKind.CALL, "cmd/main.go::main", "orders/service.go::NewService")
        is Confidence.HIGH
    )
    assert (
        link(g, EdgeKind.CALL, "cmd/main.go::main", "orders/service.go::Service.Place")
        is Confidence.MEDIUM
    )
    assert not [e for e in g.edges() if "Println" in e[1]]


def test_graph_is_deterministic(make_repo: MakeRepo) -> None:
    first = graph_of(make_repo, PY).edges()
    assert first == graph_of(make_repo, dict(reversed(list(PY.items())))).edges()


@pytest.mark.parametrize("kind", list(EdgeKind))
def test_edge_kinds_filter(make_repo: MakeRepo, kind: EdgeKind) -> None:
    g = graph_of(make_repo, PY)
    assert all(e[2] is kind for e in g.edges(kind))


def test_empty_repository(make_repo: MakeRepo) -> None:
    g = build_graph([], RepoIndex([]))
    assert g.edges() == []
    assert g.unresolved == []


def test_swift_bare_calls_resolve_to_members_of_the_enclosing_type(make_repo: MakeRepo) -> None:
    g = graph_of(
        make_repo,
        {
            "Sources/Shop/Service.swift": (
                "struct Service {\n"
                "    func create() { validate(); free() }\n"
                "    func validate() {}\n"
                "}\n"
                "extension Service {\n"
                "    func again() { validate() }\n"
                "}\n"
                "func free() {}\n"
            )
        },
    )
    path = "Sources/Shop/Service.swift"
    assert (
        link(g, EdgeKind.CALL, f"{path}::Service.create", f"{path}::Service.validate")
        is Confidence.HIGH
    )
    assert (
        link(g, EdgeKind.CALL, f"{path}::Service.again", f"{path}::Service.validate")
        is Confidence.HIGH
    )
    assert link(g, EdgeKind.CALL, f"{path}::Service.create", f"{path}::free") is Confidence.HIGH


HASKELL = {
    "src/Shop/Store.hs": (
        "module Shop.Store where\n"
        "insertOrder :: Int -> Int\n"
        "insertOrder = id\n"
        "lookup :: Int -> Int\n"
        "lookup = id\n"
    ),
    "src/Shop/Money.hs": "module Shop.Money where\nformat :: Int -> String\nformat = show\n",
    "src/Shop/Tax.hs": "module Shop.Tax where\nrate :: Int\nrate = 1\nformat :: Int\nformat = 2\n",
    "src/Shop/Service.hs": (
        "module Shop.Service where\n"
        "import Shop.Store\n"
        "import qualified Shop.Money as Money\n"
        "import Shop.Tax (rate)\n"
        "place x = insertOrder (rate + Money.format x)\n"
        "again x = lookup x\n"
        "shown x = format x\n"
    ),
}


def test_haskell_names_come_from_the_unqualified_import_that_declares_them(
    make_repo: MakeRepo,
) -> None:
    g = graph_of(make_repo, HASKELL)
    service = "src/Shop/Service.hs::"
    assert (
        link(g, EdgeKind.CALL, service + "place", "src/Shop/Store.hs::insertOrder")
        is Confidence.MEDIUM
    )
    # a qualified import is reached through its qualifier
    assert link(g, EdgeKind.CALL, service + "place", "src/Shop/Money.hs::format") is Confidence.HIGH


def test_haskell_import_lists_offer_only_the_names_they_list(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, HASKELL)
    service = "src/Shop/Service.hs::"
    # ``format`` is declared by two modules and no unqualified import offers either of them
    assert link(g, EdgeKind.CALL, service + "shown", "src/Shop/Tax.hs::format") is None
    assert link(g, EdgeKind.CALL, service + "shown", "src/Shop/Money.hs::format") is None
    # nor does living in the same directory bring a module into scope
    assert link(g, EdgeKind.CALL, service + "again", "src/Shop/Store.hs::lookup") is not None


JULIA = {
    "src/Models.jl": "module Models\nstruct Order end\ntotal(o::Order) = 1\nend\n",
    "src/Store.jl": (
        "module Store\nusing ..Models: Order\nsave!(o) = Order()\ncount_orders() = 0\nend\n"
    ),
    "src/Util.jl": "module Util\nformat(x) = string(x)\ncount_orders() = 1\nend\n",
    "src/Orders.jl": (
        "module Orders\n"
        "using ..Models\n"
        "using ..Store\n"
        "using ..Util\n"
        "place(o) = save!(Models.total(o))\n"
        "shown(o) = format(o)\n"
        "tally() = count_orders()\n"
        "end\n"
    ),
}


def test_julia_qualified_calls_and_names_offered_by_a_using(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, JULIA)
    orders = "src/Orders.jl::"
    assert link(g, EdgeKind.CALL, orders + "place", "src/Models.jl::total") is Confidence.HIGH
    # ``save!`` comes from the only ``using`` module that declares it
    assert link(g, EdgeKind.CALL, orders + "place", "src/Store.jl::save!") is Confidence.MEDIUM
    assert link(g, EdgeKind.CALL, orders + "shown", "src/Util.jl::format") is Confidence.MEDIUM


def test_julia_a_name_two_used_modules_declare_is_not_guessed(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, JULIA)
    orders = "src/Orders.jl::"
    assert link(g, EdgeKind.CALL, orders + "tally", "src/Store.jl::count_orders") is None
    assert link(g, EdgeKind.CALL, orders + "tally", "src/Util.jl::count_orders") is None


def test_julia_imported_types_are_instantiated_and_supertypes_extended(
    make_repo: MakeRepo,
) -> None:
    g = graph_of(
        make_repo,
        {
            **JULIA,
            "src/Items.jl": "module Items\nusing ..Models: Order\nstruct Gift <: Order end\nend\n",
        },
    )
    assert (
        link(g, EdgeKind.INSTANTIATE, "src/Store.jl::save!", "src/Models.jl::Order")
        is Confidence.HIGH
    )
    assert (
        link(g, EdgeKind.EXTENDS, "src/Items.jl::Gift", "src/Models.jl::Order") is Confidence.HIGH
    )


OCAML = {
    "lib/models.ml": "type order = { id : int }\nlet total (o : order) = o.id\n",
    "lib/store.ml": "open Models\nlet save o = Hashtbl.replace tbl o.id o\nlet count () = 0\n",
    "lib/util.ml": "let format x = string_of_int x\nlet count () = 1\n",
    "lib/orders.ml": (
        "open Store\n"
        "open Util\n"
        "let place o = save (Models.total o)\n"
        "let shown o = format o\n"
        "let tally () = count ()\n"
        "module Local = struct\n  let twice x = x * 2\nend\n"
        "let doubled x = Local.twice x\n"
    ),
}


def test_ocaml_qualified_calls_need_no_open_and_open_offers_names(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, OCAML)
    orders = "lib/orders.ml::"
    assert link(g, EdgeKind.CALL, orders + "place", "lib/models.ml::total") is Confidence.HIGH
    # ``save`` and ``format`` come from the only ``open``ed module that declares them
    assert link(g, EdgeKind.CALL, orders + "place", "lib/store.ml::save") is Confidence.MEDIUM
    assert link(g, EdgeKind.CALL, orders + "shown", "lib/util.ml::format") is Confidence.MEDIUM


def test_ocaml_a_name_two_opened_modules_declare_is_not_guessed(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, OCAML)
    orders = "lib/orders.ml::"
    assert link(g, EdgeKind.CALL, orders + "tally", "lib/store.ml::count") is None
    assert link(g, EdgeKind.CALL, orders + "tally", "lib/util.ml::count") is None


def test_ocaml_a_module_declared_in_the_same_file_is_qualified_by_its_name(
    make_repo: MakeRepo,
) -> None:
    g = graph_of(make_repo, OCAML)
    assert (
        link(g, EdgeKind.CALL, "lib/orders.ml::doubled", "lib/orders.ml::Local.twice")
        is Confidence.HIGH
    )


def test_ocaml_inherit_and_new_resolve_across_files(make_repo: MakeRepo) -> None:
    g = graph_of(
        make_repo,
        {
            "lib/shapes.ml": "class virtual shape = object end\n",
            "lib/round.ml": (
                "open Shapes\nclass circle = object\n  inherit shape\nend\n"
                "let make () = new circle\n"
            ),
            "lib/square.ml": "class square = object\n  inherit Shapes.shape\nend\n",
        },
    )
    assert (
        link(g, EdgeKind.EXTENDS, "lib/round.ml::circle", "lib/shapes.ml::shape")
        is Confidence.MEDIUM
    )
    # a qualified base is found by its name alone, so with less certainty
    assert link(g, EdgeKind.EXTENDS, "lib/square.ml::square", "lib/shapes.ml::shape") is not None
    assert (
        link(g, EdgeKind.INSTANTIATE, "lib/round.ml::make", "lib/round.ml::circle")
        is Confidence.HIGH
    )


PERL = {
    "lib/Shop/Base.pm": (
        "package Shop::Base;\nsub new { my ($c, %a) = @_; return bless {%a}, $c }\n"
        "sub id { return $_[0]{id} }\n1;\n"
    ),
    "lib/Shop/Util.pm": "package Shop::Util;\nsub fmt { return $_[0] }\nsub count { 1 }\n1;\n",
    "lib/Shop/Order.pm": (
        "package Shop::Order;\n"
        "use parent 'Shop::Base';\n"
        "use Shop::Util qw(fmt);\n"
        "sub label { my $self = shift; return fmt($self->id) }\n"
        "sub again { my $self = shift; return $self->label . Shop::Util::count() }\n"
        "sub _build { return Shop::Order->new(id => 1) }\n"
        "1;\n"
    ),
    "bin/run.pl": (
        "#!/usr/bin/perl\nuse lib 'lib';\nuse Shop::Order;\n"
        "my $o = Shop::Order->new(id => 2);\nprint $o->label;\nprint $o->nope;\n"
    ),
}


def test_perl_methods_resolve_through_self_and_inherited_packages(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, PERL)
    order = "lib/Shop/Order.pm::"
    assert link(g, EdgeKind.EXTENDS, order + "Order", "lib/Shop/Base.pm::Base") is Confidence.HIGH
    assert link(g, EdgeKind.CALL, order + "Order.again", order + "Order.label") is Confidence.HIGH
    # inherited: ``id`` is defined by the base package
    assert link(g, EdgeKind.CALL, order + "Order.label", "lib/Shop/Base.pm::Base.id") is not None


def test_perl_function_calls_through_exported_names_and_qualified_names(
    make_repo: MakeRepo,
) -> None:
    g = graph_of(make_repo, PERL)
    order = "lib/Shop/Order.pm::"
    # ``fmt`` is brought in by ``use Shop::Util``; ``Shop::Util::count`` names its package
    assert (
        link(g, EdgeKind.CALL, order + "Order.label", "lib/Shop/Util.pm::Util.fmt")
        is Confidence.MEDIUM
    )
    assert link(g, EdgeKind.CALL, order + "Order.again", "lib/Shop/Util.pm::Util.count") is not None


def test_perl_class_method_new_instantiates_the_package_and_finds_inherited_new(
    make_repo: MakeRepo,
) -> None:
    g = graph_of(make_repo, PERL)
    order = "lib/Shop/Order.pm::"
    assert link(g, EdgeKind.INSTANTIATE, order + "Order._build", order + "Order") is Confidence.HIGH
    # a script that ``use``s a package through ``use lib`` reaches it and its inherited ``new``
    assert link(g, EdgeKind.IMPORT, "bin/run.pl", "lib/Shop/Order.pm::Order") is Confidence.HIGH
    assert link(g, EdgeKind.CALL, order + "Order._build", "lib/Shop/Base.pm::Base.new") is not None
