from __future__ import annotations

from pathlib import Path

import pytest

from codetour.entry import detect_entry_points
from codetour.parse import parse_repo
from codetour.scan import scan_repo

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"

EXPECTED: dict[str, list[tuple[str, str, str, str]]] = {
    "fastapi-service": [
        ("http", "fastapi", "app/main.py", "GET /health"),
        ("http", "fastapi", "app/routers/orders.py", "POST /"),
        ("http", "fastapi", "app/routers/orders.py", "GET /{order_id}"),
    ],
    "express-app": [
        ("program", "node", "src/admin.ts", "bin shop-admin"),
        ("http", "express", "src/routes/orders.ts", "POST /"),
        ("http", "express", "src/routes/orders.ts", "GET /:id"),
        ("http", "express", "src/server.ts", "GET /health"),
    ],
    "spring-boot-app": [
        (
            "program",
            "java",
            "src/main/java/com/example/shop/ShopApplication.java",
            "static void main",
        ),
        ("http", "spring", "src/main/java/com/example/shop/OrderController.java", "POST /orders"),
        (
            "http",
            "spring",
            "src/main/java/com/example/shop/OrderController.java",
            "GET /orders/{id}",
        ),
    ],
    "go-cli": [
        ("program", "go", "cmd/shop/main.go", "func main"),
        ("cli", "cobra", "cmd/shop/main.go", "cobra command"),
    ],
    "aspnet-app": [
        ("http", "aspnet", "Controllers/OrdersController.cs", "POST /orders"),
        ("http", "aspnet", "Controllers/OrdersController.cs", "GET /orders/{id}"),
        ("http", "aspnet", "Program.cs", "GET /health"),
    ],
    "ktor-app": [
        ("program", "kotlin", "src/main/kotlin/com/example/shop/Application.kt", "fun main"),
        ("http", "ktor", "src/main/kotlin/com/example/shop/Application.kt", "POST /orders"),
        ("http", "ktor", "src/main/kotlin/com/example/shop/Application.kt", "GET /orders/{id}"),
    ],
    "laravel-app": [
        ("program", "php", "public/index.php", "web entry index.php"),
        ("http", "laravel", "routes/web.php", "POST /orders"),
        ("http", "laravel", "routes/web.php", "GET /orders/{id}"),
    ],
    "rails-app": [
        ("program", "ruby", "lib/shop.rb", "__FILE__ guard"),
        ("http", "rails", "config/routes.rb", "POST /orders"),
        ("http", "rails", "config/routes.rb", "GET /orders/:id"),
        ("http", "rails", "config/routes.rb", "GET /customers"),
        ("http", "rails", "config/routes.rb", "GET /customers/:id"),
    ],
    "vapor-app": [
        ("program", "swift", "Sources/App/entrypoint.swift", "@main"),
        ("http", "vapor", "Sources/App/routes.swift", "POST /orders"),
        ("http", "vapor", "Sources/App/routes.swift", "GET /orders/:id"),
    ],
    "crow-app": [
        ("program", "cpp", "src/main.cpp", "int main"),
        ("http", "crow", "src/routes.cpp", "POST /orders"),
        ("http", "crow", "src/routes.cpp", "GET /orders/<int>"),
    ],
    "http4s-app": [
        ("program", "scala", "src/main/scala/com/example/shop/Main.scala", "object Main"),
        ("http", "http4s", "src/main/scala/com/example/shop/Routes.scala", "POST /orders"),
        ("http", "http4s", "src/main/scala/com/example/shop/Routes.scala", "GET /orders/{id}"),
    ],
    "phoenix-app": [
        ("program", "elixir", "lib/shop/application.ex", "application Shop.Application"),
        ("http", "phoenix", "lib/shop_web/router.ex", "POST /api/orders"),
        ("http", "phoenix", "lib/shop_web/router.ex", "GET /api/orders/:id"),
        ("http", "phoenix", "lib/shop_web/router.ex", "GET /api/customers"),
        ("http", "phoenix", "lib/shop_web/router.ex", "GET /api/customers/:id"),
    ],
    "lapis-app": [
        ("http", "lapis", "app.lua", "GET /"),
        ("http", "lapis", "app.lua", "POST /orders"),
        ("http", "lapis", "app.lua", "GET /orders/:id"),
        ("http", "lapis", "app.lua", "ANY /customers/:id"),
    ],
    "shelf-app": [
        ("program", "dart", "bin/server.dart", "void main"),
        ("http", "shelf", "lib/src/routes.dart", "GET /"),
        ("http", "shelf", "lib/src/routes.dart", "POST /orders"),
        ("http", "shelf", "lib/src/routes.dart", "GET /orders/:id"),
    ],
    "httpz-app": [
        ("program", "zig", "src/main.zig", "fn main"),
        ("http", "httpz", "src/routes.zig", "GET /"),
        ("http", "httpz", "src/routes.zig", "POST /orders"),
        ("http", "httpz", "src/routes.zig", "GET /orders/:id"),
    ],
    "scotty-app": [
        ("program", "haskell", "app/Main.hs", "main"),
        ("http", "scotty", "src/Shop/Routes.hs", "GET /"),
        ("http", "scotty", "src/Shop/Routes.hs", "POST /orders"),
        ("http", "scotty", "src/Shop/Routes.hs", "GET /orders/:id"),
    ],
    "dream-app": [
        ("program", "ocaml", "bin/main.ml", "let () ="),
        ("http", "dream", "lib/routes.ml", "GET /orders/:id"),
        ("http", "dream", "lib/routes.ml", "POST /orders"),
        ("http", "dream", "lib/routes.ml", "POST /orders/:id/pay"),
    ],
    "mojo-app": [
        ("program", "perl", "bin/shop.pl", "perl script"),
        ("http", "mojolicious", "lib/Shop.pm", "GET /orders/:id"),
        ("http", "mojolicious", "lib/Shop.pm", "POST /orders"),
        ("http", "mojolicious", "lib/Shop.pm", "POST /orders/:id/pay"),
    ],
    "giraffe-app": [
        ("program", "fsharp", "src/Program.fs", "[<EntryPoint>]"),
        ("http", "giraffe", "src/Program.fs", "GET /health"),
        ("http", "giraffe", "src/Program.fs", "POST /orders"),
        ("http", "giraffe", "src/Program.fs", "GET /orders/{int}"),
    ],
    "shell-tool": [
        ("program", "shell", "bin/backup.sh", "shell script"),
        ("program", "shell", "bin/restore.sh", "shell script"),
    ],
    "oxygen-app": [
        ("program", "julia", "bin/server.jl", "PROGRAM_FILE guard"),
        ("http", "oxygen", "src/Routes.jl", "GET /"),
        ("http", "oxygen", "src/Routes.jl", "POST /orders"),
        ("http", "oxygen", "src/Routes.jl", "GET /orders/{id}"),
    ],
    "rust-axum": [
        ("program", "rust", "src/main.rs", "fn main"),
        ("http", "axum", "src/routes.rs", "POST /orders"),
        ("http", "axum", "src/routes.rs", "GET /orders/:id"),
    ],
}


def entries(name: str) -> list[tuple[str, str, str, str]]:
    root = FIXTURES / name
    outcome = parse_repo(root, scan_repo(root).files)
    manifests = {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
        for p in root.rglob("package.json")
    }
    found = detect_entry_points(
        outcome.parses, lambda rel: (root / rel).read_text(encoding="utf-8"), manifests
    )
    return [(e.kind.value, e.framework, e.path, e.label) for e in found]


def test_every_fixture_repository_has_an_expectation() -> None:
    assert sorted(EXPECTED) == sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_fixture_entry_points(name: str) -> None:
    assert entries(name) == EXPECTED[name]
