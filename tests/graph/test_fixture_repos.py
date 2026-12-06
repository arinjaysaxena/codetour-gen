from __future__ import annotations

from pathlib import Path

import pytest

from codetour.graph import (
    CodeGraph,
    Confidence,
    EdgeKind,
    RepoIndex,
    ResolvedImport,
    ResolveStatus,
    SymbolTable,
    build_graph,
    resolve_imports,
)
from codetour.parse import parse_repo
from codetour.scan import scan_repo

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"
REPOS = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())


def resolve_fixture(name: str) -> list[ResolvedImport]:
    root = FIXTURES / name
    outcome = parse_repo(root, scan_repo(root).files)
    index = RepoIndex.from_repo(root, [p.path for p in outcome.parses])
    return resolve_imports(outcome.parses, index, SymbolTable(outcome.parses))


@pytest.mark.parametrize("name", REPOS)
def test_no_import_is_left_unresolved(name: str) -> None:
    imports = resolve_fixture(name)
    assert imports
    assert [i for i in imports if i.status is ResolveStatus.UNRESOLVED] == []


@pytest.mark.parametrize("name", REPOS)
def test_resolution_is_deterministic(name: str) -> None:
    assert resolve_fixture(name) == resolve_fixture(name)


def edges(name: str) -> set[tuple[str, str]]:
    return {
        (i.importer, t)
        for i in resolve_fixture(name)
        if i.status is ResolveStatus.RESOLVED
        for t in i.targets
    }


def test_fastapi_service_internal_graph() -> None:
    assert edges("fastapi-service") >= {
        ("app/main.py", "app/routers/orders.py"),
        ("app/routers/orders.py", "app/services/order_service.py"),
        ("app/services/order_service.py", "app/db.py"),
        ("app/db.py", "app/models.py"),
    }


def test_express_app_internal_graph() -> None:
    assert edges("express-app") >= {
        ("src/server.ts", "src/routes/orders.ts"),
        ("src/routes/orders.ts", "src/services/orderService.ts"),
        ("src/services/orderService.ts", "src/db.ts"),
    }


def test_go_cli_internal_graph() -> None:
    targets = {t for s, t in edges("go-cli") if s == "cmd/shop/main.go"}
    assert any(t.startswith("internal/orders/") for t in targets)
    assert any(t.startswith("internal/store/") for t in targets)


def test_rust_and_java_internal_graphs() -> None:
    assert ("src/main.rs", "src/routes.rs") in edges("rust-axum")
    assert ("src/routes.rs", "src/models.rs") in edges("rust-axum")
    java = edges("spring-boot-app")
    assert java == set() or all(a.endswith(".java") and b.endswith(".java") for a, b in java)


def graph_for(name: str) -> CodeGraph:
    root = FIXTURES / name
    outcome = parse_repo(root, scan_repo(root).files)
    index = RepoIndex.from_repo(root, [p.path for p in outcome.parses])
    return build_graph(outcome.parses, index)


def has(g: CodeGraph, kind: EdgeKind, src: str, dst: str, at_least: Confidence) -> bool:
    rank = {Confidence.LOW: 0, Confidence.MEDIUM: 1, Confidence.HIGH: 2}
    return any(
        (s, d, k) == (src, dst, kind) and rank[c] >= rank[at_least] for s, d, k, c, _ in g.edges()
    )


def test_fastapi_request_path_is_connected() -> None:
    g = graph_for("fastapi-service")
    M = Confidence.MEDIUM
    assert has(
        g,
        EdgeKind.CALL,
        "app/routers/orders.py::create_order",
        "app/services/order_service.py::OrderService.place",
        M,
    )
    assert has(
        g,
        EdgeKind.CALL,
        "app/services/order_service.py::OrderService.place",
        "app/db.py::OrderRepo.save",
        M,
    )
    assert has(
        g,
        EdgeKind.INSTANTIATE,
        "app/services/order_service.py::OrderService.place",
        "app/models.py::Order",
        Confidence.HIGH,
    )


def test_express_request_path_is_connected() -> None:
    g = graph_for("express-app")
    M = Confidence.MEDIUM
    assert has(
        g,
        EdgeKind.CALL,
        "src/routes/orders.ts",
        "src/services/orderService.ts::OrderService.place",
        M,
    ) or any(
        d == "src/services/orderService.ts::OrderService.place"
        for _, d, *_ in g.edges(EdgeKind.CALL, M)
    )
    assert has(
        g,
        EdgeKind.CALL,
        "src/services/orderService.ts::OrderService.place",
        "src/db.ts::Database.insert",
        M,
    )


def test_go_and_java_and_rust_paths_are_connected() -> None:
    M = Confidence.MEDIUM
    go = graph_for("go-cli")
    assert has(
        go,
        EdgeKind.CALL,
        "cmd/shop/main.go::main",
        "internal/orders/service.go::NewService",
        Confidence.HIGH,
    )
    assert has(
        go,
        EdgeKind.CALL,
        "internal/orders/service.go::Service.Place",
        "internal/store/memory.go::Memory.Insert",
        Confidence.LOW,  # `s.store.Insert`: the field's type is an interface, so name match only
    )
    java = graph_for("spring-boot-app")
    base = "src/main/java/com/example/shop/"
    assert has(
        java,
        EdgeKind.CALL,
        f"{base}OrderController.java::OrderController.create",
        f"{base}OrderService.java::OrderService.place",
        M,
    )
    rust = graph_for("rust-axum")
    assert has(rust, EdgeKind.CALL, "src/routes.rs::create_order", "src/db.rs::Db.insert", M)


@pytest.mark.parametrize("name", REPOS)
def test_no_self_loops_and_every_edge_has_known_endpoints(name: str) -> None:
    g = graph_for(name)
    nodes = set(g.graph.nodes)
    for src, dst, kind, _, _ in g.edges():
        assert src in nodes
        assert dst in nodes
        if kind is EdgeKind.CALL:
            assert src != dst
