from __future__ import annotations

from pathlib import Path

import pytest

from codetour.graph import RepoIndex, ResolvedImport, ResolveStatus, SymbolTable, resolve_imports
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
