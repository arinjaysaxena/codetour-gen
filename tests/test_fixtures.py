"""The fixture repositories are the inputs for every later golden test: pin their shape."""

from __future__ import annotations

from pathlib import Path

import pytest

from codetour.scan import Language, scan_repo

REPOS = Path(__file__).parent / "fixtures" / "repos"

EXPECTED: dict[str, dict[Language, int]] = {
    "fastapi-service": {Language.PYTHON: 5},
    "express-app": {Language.TYPESCRIPT: 5},
    "spring-boot-app": {Language.JAVA: 5},
    "go-cli": {Language.GO: 4},
    "rust-axum": {Language.RUST: 4},
    "aspnet-app": {Language.CSHARP: 6},
    "ktor-app": {Language.KOTLIN: 5},
    "laravel-app": {Language.PHP: 7},
    "rails-app": {Language.RUBY: 8},
    "vapor-app": {Language.SWIFT: 7},
    "crow-app": {Language.CPP: 8},
    "http4s-app": {Language.SCALA: 6},
    "phoenix-app": {Language.ELIXIR: 9},
    "lapis-app": {Language.LUA: 7},
    "shelf-app": {Language.DART: 6},
    "httpz-app": {Language.ZIG: 6},
    "scotty-app": {Language.HASKELL: 6},
    "oxygen-app": {Language.JULIA: 7},
    "dream-app": {Language.OCAML: 8},
    "mojo-app": {Language.PERL: 7},
    "shell-tool": {Language.BASH: 7},
    "giraffe-app": {Language.FSHARP: 6},
}

MARKERS: dict[str, tuple[str, str]] = {
    "fastapi-service": ("app/main.py", "FastAPI("),
    "express-app": ("src/server.ts", "app.listen("),
    "spring-boot-app": ("src/main/java/com/example/shop/OrderController.java", "@RestController"),
    "go-cli": ("cmd/shop/main.go", "cobra.Command"),
    "rust-axum": ("src/routes.rs", "Router::new()"),
    "laravel-app": ("routes/web.php", "Route::post("),
    "rails-app": ("config/routes.rb", "routes.draw"),
    "vapor-app": ("Sources/App/routes.swift", "app.post("),
    "crow-app": ("src/routes.cpp", "CROW_ROUTE("),
    "http4s-app": ("src/main/scala/com/example/shop/Routes.scala", "HttpRoutes.of[IO]"),
    "phoenix-app": ("lib/shop_web/router.ex", "use ShopWeb, :router"),
    "lapis-app": ("app.lua", "lapis.Application()"),
    "shelf-app": ("lib/src/routes.dart", "Router()"),
    "httpz-app": ("src/routes.zig", "router.get("),
    "scotty-app": ("src/Shop/Routes.hs", "scotty port"),
    "oxygen-app": ("src/Routes.jl", "@get "),
    "dream-app": ("lib/routes.ml", "Dream.router"),
    "mojo-app": ("lib/Shop.pm", "$self->routes"),
    "shell-tool": ("bin/backup.sh", "load_config"),
    "giraffe-app": ("src/Program.fs", "GET >=> route"),
    "ktor-app": ("src/main/kotlin/com/example/shop/Application.kt", "embeddedServer("),
    "aspnet-app": ("Controllers/OrdersController.cs", "[ApiController]"),
}


def test_the_fixture_repositories_exist() -> None:
    assert sorted(p.name for p in REPOS.iterdir() if p.is_dir()) == sorted(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_scan_counts_match(name: str) -> None:
    result = scan_repo(REPOS / name)
    assert result.count_by_language() == EXPECTED[name]
    assert not result.truncated
    # Only empty package markers may be skipped.
    assert all(path.endswith("__init__.py") for path, _ in result.skipped)


@pytest.mark.parametrize("name", sorted(MARKERS))
def test_each_fixture_contains_its_framework_entry_marker(name: str) -> None:
    rel, marker = MARKERS[name]
    assert marker in (REPOS / name / rel).read_text(encoding="utf-8")


def test_scan_paths_are_posix_and_sorted() -> None:
    result = scan_repo(REPOS / "spring-boot-app")
    paths = [f.path for f in result.files]
    assert paths == sorted(paths)
    assert all("\\" not in p for p in paths)
    assert paths[0].startswith("src/main/java/com/example/shop/")
