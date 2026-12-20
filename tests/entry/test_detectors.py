from __future__ import annotations

import json
from collections.abc import Mapping
from textwrap import dedent

import pytest

from codetour.entry import EntryKind, EntryPoint, detect_entry_points
from codetour.parse import parse_source
from codetour.scan.languages import detect_language


def detect(
    files: Mapping[str, str], manifests: Mapping[str, str] | None = None
) -> list[EntryPoint]:
    texts = {p: dedent(s) for p, s in files.items()}
    parses = []
    for path, text in texts.items():
        language = detect_language(path)
        assert language is not None
        parses.append(parse_source(text.encode(), language).model_copy(update={"path": path}))
    return detect_entry_points(parses, texts.__getitem__, manifests)


def summary(entries: list[EntryPoint]) -> list[tuple[str, str, str]]:
    return [(e.kind.value, e.framework, e.label) for e in entries]


class TestProgramEntries:
    def test_python_main_guard_and_dunder_main(self) -> None:
        out = detect(
            {
                "tool.py": "def run():\n    pass\n\nif __name__ == '__main__':\n    run()\n",
                "pkg/__main__.py": "import pkg\n",
                "lib.py": "def f():\n    pass\n",
            }
        )
        assert [(e.path, e.line, e.label) for e in out] == [
            ("pkg/__main__.py", 1, "python -m entry"),
            ("tool.py", 4, "__main__ guard"),
        ]

    def test_go_main_only_in_package_main(self) -> None:
        out = detect(
            {
                "cmd/a/main.go": "package main\n\nfunc main() {}\n",
                "lib/lib.go": "package lib\n\nfunc main() {}\n",
            }
        )
        assert [(e.path, e.symbol) for e in out] == [("cmd/a/main.go", "main")]

    def test_rust_main_only_in_binary_roots(self) -> None:
        out = detect(
            {"src/main.rs": "fn main() {}\n", "src/m.rs": "mod inner { pub fn main() {} }\n"}
        )
        assert [(e.path, e.label) for e in out] == [("src/main.rs", "fn main")]

    def test_java_main_needs_static_and_string_args(self) -> None:
        out = detect(
            {
                "A.java": ("public class A {\n  public static void main(String[] args) {}\n}\n"),
                "B.java": "public class B {\n  public void main() {}\n}\n",
            }
        )
        assert [(e.path, e.symbol) for e in out] == [("A.java", "A.main")]

    def test_package_json_bin_maps_built_file_back_to_source(self) -> None:
        manifest = json.dumps({"name": "x", "bin": {"x-admin": "dist/admin.js"}})
        out = detect(
            {"src/admin.ts": "export {};\n", "src/other.ts": "export {};\n"},
            {"package.json": manifest},
        )
        assert summary(out) == [("program", "node", "bin x-admin")]
        assert out[0].path == "src/admin.ts"

    def test_package_json_bin_string_form_and_workspace_prefix(self) -> None:
        manifest = json.dumps({"name": "cli", "bin": "./lib/cli.js"})
        out = detect({"tools/src/cli.js": "x\n"}, {"tools/package.json": manifest})
        assert [(e.path, e.label) for e in out] == [("tools/src/cli.js", "bin cli")]

    def test_package_json_bin_ignores_missing_sources_and_bad_json(self) -> None:
        assert detect({"a.ts": "x\n"}, {"package.json": "{not json"}) == []
        assert (
            detect({"a.ts": "x\n"}, {"package.json": json.dumps({"bin": {"z": "dist/z.js"}})}) == []
        )


class TestCliFrameworks:
    @pytest.mark.parametrize(
        ("path", "source", "framework"),
        [
            ("a.py", "import typer\napp = typer.Typer()\n", "typer"),
            ("a.py", "import click\n\n@click.group()\ndef cli():\n    pass\n", "click"),
            ("a.py", "import argparse\np = argparse.ArgumentParser()\n", "argparse"),
            (
                "a.ts",
                "import { Command } from 'commander';\nconst p = new Command();\n",
                "commander",
            ),
            ("a.ts", "import yargs from 'yargs';\nyargs(process.argv).parse();\n", "yargs"),
            (
                "a.go",
                'package main\n\nimport "github.com/spf13/cobra"\n\nvar c = &cobra.Command{Use: "x"}\n',
                "cobra",
            ),
            (
                "A.java",
                'import picocli.CommandLine.Command;\n\n@Command(name = "x")\npublic class A {}\n',
                "picocli",
            ),
        ],
    )
    def test_detects(self, path: str, source: str, framework: str) -> None:
        out = [e for e in detect({path: source}) if e.kind is EntryKind.CLI]
        assert [e.framework for e in out] == [framework]

    def test_requires_the_import(self) -> None:
        assert detect({"a.py": "app = Typer()\n"}) == []
        assert detect({"a.py": "class ArgumentParser:\n    pass\nArgumentParser()\n"}) == []


class TestHttpFrameworks:
    def test_fastapi_routes_use_decorators(self) -> None:
        src = """\
        from fastapi import FastAPI
        app = FastAPI()

        @app.get("/health")
        def health():
            return 1

        @app.post("/orders")
        def create():
            return 2
        """
        out = detect({"main.py": src})
        assert summary(out) == [
            ("http", "fastapi", "GET /health"),
            ("http", "fastapi", "POST /orders"),
        ]
        assert out[0].symbol == "health"
        assert out[0].line == 5  # the handler's `def`, not its decorator

    def test_flask_routes(self) -> None:
        src = """\
        from flask import Flask
        app = Flask(__name__)

        @app.route("/ping")
        def ping():
            return "pong"
        """
        assert summary(detect({"app.py": src})) == [("http", "flask", "ROUTE /ping")]

    def test_django_urlconf(self) -> None:
        src = "from django.urls import path\n\nurlpatterns = [path('a/', view)]\n"
        out = detect({"shop/urls.py": src, "shop/other.py": src})
        assert [(e.path, e.framework) for e in out] == [("shop/urls.py", "django")]

    def test_express_and_fastify(self) -> None:
        express = "import express from 'express';\nconst app = express();\napp.get('/h', (q, r) => r);\napp.use('/x', y);\n"
        fastify = (
            "import Fastify from 'fastify';\nconst f = Fastify();\nf.post('/p', async () => 1);\n"
        )
        out = detect({"s.ts": express, "f.ts": fastify})
        assert sorted(summary(out)) == [
            ("http", "express", "GET /h"),
            ("http", "fastify", "POST /p"),
        ]

    def test_js_route_calls_need_the_framework_import(self) -> None:
        assert detect({"c.ts": "cache.get('/x');\n"}) == []

    def test_nextjs_requires_dependency_and_maps_paths(self) -> None:
        manifest = json.dumps({"dependencies": {"next": "14"}})
        files = {
            "src/app/api/orders/route.ts": "export function GET() {}\n",
            "src/app/(shop)/cart/page.tsx": "export default function P() {}\n",
            "pages/api/ping.ts": "export default function h() {}\n",
            "pages/index.tsx": "export default function H() {}\n",
            "pages/_app.tsx": "export default function A() {}\n",
        }
        out = detect(files, {"package.json": manifest})
        assert sorted(summary(out)) == [
            ("http", "nextjs", "route /api/orders"),
            ("http", "nextjs", "route /api/ping"),
            ("ui", "nextjs", "page /"),
            ("ui", "nextjs", "page /cart"),
        ]
        assert detect(files) == []

    def test_spring_controller_combines_class_and_method_paths(self) -> None:
        src = """\
        import org.springframework.web.bind.annotation.RestController;

        @RestController
        @RequestMapping("/orders")
        public class C {
            @PostMapping
            public void create() {}

            @GetMapping("/{id}")
            public void read() {}

            public void helper() {}
        }
        """
        out = detect({"C.java": src})
        assert summary(out) == [
            ("http", "spring", "POST /orders"),
            ("http", "spring", "GET /orders/{id}"),
        ]
        assert out[1].symbol == "C.read"

    def test_go_frameworks(self) -> None:
        std = 'package main\n\nimport "net/http"\n\nfunc init() { http.HandleFunc("/status", h) }\n'
        gin = 'package main\n\nimport "github.com/gin-gonic/gin"\n\nfunc r(e *gin.Engine) { e.GET("/g", h) }\n'
        chi = 'package main\n\nimport "github.com/go-chi/chi/v5"\n\nfunc r(m chi.Router) { m.Post("/c", h) }\n'
        out = detect({"a.go": std, "b.go": gin, "c.go": chi})
        assert sorted(summary(out)) == [
            ("http", "chi", "POST /c"),
            ("http", "gin", "GET /g"),
            ("http", "net/http", "ANY /status"),
        ]

    def test_axum_and_actix(self) -> None:
        axum = 'use axum::{routing::get, Router};\n\nfn r() -> Router { Router::new().route("/a", get(h)) }\n'
        actix = 'use actix_web::get;\n\n#[get("/b")]\nasync fn b() {}\n'
        out = detect({"a.rs": axum, "b.rs": actix})
        assert sorted(summary(out)) == [("http", "actix", "GET /b"), ("http", "axum", "GET /a")]


class TestUiAndJobs:
    def test_react_root(self) -> None:
        src = "import { createRoot } from 'react-dom/client';\ncreateRoot(el).render(app);\n"
        assert summary(detect({"main.tsx": src})) == [("ui", "react", "React root")]
        assert detect({"main.tsx": "createRoot(el);\n"}) == []

    def test_celery_tasks(self) -> None:
        src = """\
        from celery import Celery, shared_task
        app = Celery()

        @app.task
        def a():
            pass

        @shared_task(bind=True)
        def b(self):
            pass

        def plain():
            pass
        """
        assert summary(detect({"t.py": src})) == [
            ("job", "celery", "task a"),
            ("job", "celery", "task b"),
        ]

    def test_node_cron_and_spring_scheduled(self) -> None:
        cron = "import cron from 'node-cron';\ncron.schedule('* * * * *', run);\n"
        java = """\
        import org.springframework.scheduling.annotation.Scheduled;
        public class J {
            @Scheduled(fixedRate = 1000)
            public void tick() {}
        }
        """
        out = detect({"c.ts": cron, "J.java": java})
        assert sorted(summary(out)) == [
            ("job", "node-cron", "cron schedule"),
            ("job", "spring", "scheduled tick"),
        ]


def test_results_are_ordered_by_kind_then_path() -> None:
    out = detect(
        {
            "z.py": "if __name__ == '__main__':\n    pass\n",
            "a.go": 'package main\n\nimport "net/http"\n\nfunc init() { http.Handle("/x", h) }\n',
        }
    )
    assert [e.kind for e in out] == [EntryKind.PROGRAM, EntryKind.HTTP]


class TestDotnet:
    def test_static_main_only(self) -> None:
        out = detect(
            {
                "Program.cs": "class P { public static void Main(string[] a) {} }",
                "Other.cs": "class O { public void Main() {} }",
            }
        )
        assert summary(out) == [("program", "dotnet", "static Main")]

    def test_controller_combines_route_and_verbs(self) -> None:
        out = detect(
            {
                "C.cs": """
                using Microsoft.AspNetCore.Mvc;
                [ApiController]
                [Route("api/[controller]")]
                public class ItemsController : ControllerBase
                {
                    [HttpGet] public int List() => 1;
                    [HttpDelete("{id}")] public void Remove(int id) {}
                    public void Helper() {}
                }
                """
            }
        )
        assert summary(out) == [
            ("http", "aspnet", "GET /api/items"),
            ("http", "aspnet", "DELETE /api/items/{id}"),
        ]

    def test_minimal_api_and_import_requirement(self) -> None:
        source = 'var app = b.Build();\napp.MapPost("/orders", () => 1);\n'
        with_import = detect({"Program.cs": "using Microsoft.AspNetCore.Builder;\n" + source})
        assert summary(with_import) == [("http", "aspnet", "POST /orders")]
        assert detect({"Program.cs": source}) == []


class TestLua:
    def test_scripts_and_the_main_chunk_guard(self) -> None:
        out = detect(
            {
                "bin/tool.lua": "#!/usr/bin/env lua\nprint('hi')\n",
                "cli.lua": (
                    "local M = {}\nfunction M.run() end\n"
                    "if not pcall(debug.getlocal, 4, 1) then\n  M.run()\nend\n"
                ),
                "lib.lua": "local M = {}\nreturn M\n",
            }
        )
        assert [(e.path, e.line, e.label) for e in out] == [
            ("bin/tool.lua", 1, "lua script"),
            ("cli.lua", 3, "main chunk guard"),
        ]

    def test_love2d_entry_is_love_load_of_the_root_main(self) -> None:
        out = detect(
            {
                "main.lua": "function love.update(dt) end\nfunction love.load() end\n",
                "lib/main.lua": "function love.load() end\n",
                "game.lua": "function love.load() end\n",
            }
        )
        assert [(e.path, e.line, e.symbol) for e in out] == [
            ("lib/main.lua", 1, "love.load"),
            ("main.lua", 2, "love.load"),
        ]
        assert summary(out)[0] == ("program", "love2d", "love.load")

    def test_love2d_without_load_uses_the_first_callback(self) -> None:
        out = detect({"main.lua": "function love.draw() end\nfunction love.update() end\n"})
        assert [(e.line, e.label) for e in out] == [(1, "love.draw")]

    def test_lapis_routes_need_the_import(self) -> None:
        source = (
            "local app = lapis.Application()\n"
            'app:get("/", function() end)\n'
            'app:post("/orders", json_params(function() end))\n'
            'app:get("orders", "/orders/:id", function() end)\n'
            'app:match("customers", "/customers/:id", function() end)\n'
            'app:get("not a path", function() end)\n'
        )
        assert detect({"app.lua": source}) == []
        found = detect({"app.lua": 'local lapis = require("lapis")\n' + source})
        assert summary(found) == [
            ("http", "lapis", "GET /"),
            ("http", "lapis", "POST /orders"),
            ("http", "lapis", "GET /orders/:id"),
            ("http", "lapis", "ANY /customers/:id"),
        ]


class TestDart:
    def test_main_of_executables_and_flutter_apps(self) -> None:
        out = detect(
            {
                "bin/server.dart": "void main(List<String> args) {}\n",
                "lib/main.dart": "import 'package:flutter/material.dart';\nvoid main() { runApp(App()); }\n",
                "lib/src/util.dart": "void main() {}\n",
                "tool/gen.dart": "Future<void> main() async {}\n",
            }
        )
        assert sorted((e.path, e.kind.value, e.framework, e.label) for e in out) == [
            ("bin/server.dart", "program", "dart", "void main"),
            ("lib/main.dart", "ui", "flutter", "runApp"),
            ("tool/gen.dart", "program", "dart", "void main"),
        ]

    def test_shelf_router_routes_need_the_import(self) -> None:
        source = (
            "final router = Router();\n"
            "router.get('/', _index);\n"
            "router.post('/orders', _create);\n"
            "router.get('/orders/<id>', _show);\n"
            "router.all('/<ignored|.*>', _fallback);\n"
            "cache.get('not a path');\n"
            "@Route.delete('/orders/<id|[0-9]+>')\n"
            "Response remove(Request r) => Response.ok('');\n"
        )
        assert detect({"lib/api.dart": source}) == []
        found = detect(
            {"lib/api.dart": "import 'package:shelf_router/shelf_router.dart';\n" + source}
        )
        assert summary(found) == [
            ("http", "shelf", "GET /"),
            ("http", "shelf", "POST /orders"),
            ("http", "shelf", "GET /orders/:id"),
            ("http", "shelf", "ANY /:ignored"),
            ("http", "shelf", "DELETE /orders/:id"),
        ]

    def test_dart_frog_routes_are_files_below_routes(self) -> None:
        handler = "import 'package:dart_frog/dart_frog.dart';\nResponse onRequest(RequestContext c) => Response();\n"
        out = detect(
            {
                "routes/index.dart": handler,
                "routes/orders/[id].dart": handler,
                "routes/orders/index.dart": handler,
                "routes/helper.dart": "import 'package:dart_frog/dart_frog.dart';\nint x() => 1;\n",
                "lib/routes/other.dart": handler,
            }
        )
        assert [(e.path, e.label) for e in out] == [
            ("routes/index.dart", "ANY /"),
            ("routes/orders/[id].dart", "ANY /orders/:id"),
            ("routes/orders/index.dart", "ANY /orders"),
        ]


class TestHaskell:
    def test_an_exported_main_is_the_program_entry(self) -> None:
        out = detect(
            {
                "app/Main.hs": "module Main (main) where\nmain :: IO ()\nmain = pure ()\n",
                "src/Lib.hs": "module Lib (helper) where\nmain = pure ()\nhelper = 1\n",
            }
        )
        assert [(e.path, e.kind.value, e.framework, e.label) for e in out] == [
            ("app/Main.hs", "program", "haskell", "main")
        ]

    def test_scotty_routes_need_the_import(self) -> None:
        source = (
            "routes = do\n"
            '  get "/" $ do\n'
            '    text "hi"\n'
            '  post "/orders" createOrder\n'
            '  delete "/orders/:id" $ remove\n'
            '  get (capture "/x") nope\n'
            '  put "no slash" nope\n'
        )
        assert detect({"src/Routes.hs": source}) == []
        found = detect({"src/Routes.hs": "import Web.Scotty\n" + source})
        assert summary(found) == [
            ("http", "scotty", "GET /"),
            ("http", "scotty", "POST /orders"),
            ("http", "scotty", "DELETE /orders/:id"),
        ]


class TestJulia:
    def test_script_guard_and_main_macro_are_program_entries(self) -> None:
        out = detect(
            {
                "bin/server.jl": "using Shop\nif abspath(PROGRAM_FILE) == @__FILE__\n    Shop.serve()\nend\n",
                "bin/tool.jl": "using Shop\n@main function main(args)\nend\n",
                "src/Shop.jl": "module Shop\nserve() = 1\nend\n",
            }
        )
        assert [(e.path, e.kind.value, e.framework, e.label) for e in out] == [
            ("bin/server.jl", "program", "julia", "PROGRAM_FILE guard"),
            ("bin/tool.jl", "program", "julia", "@main"),
        ]

    def test_oxygen_routes_need_the_import(self) -> None:
        source = (
            '@get "/" function index(req)\nend\n'
            '@post("/orders", create)\n'
            '@delete "/orders/{id}" remove\n'
            '@get "no slash" nope\n'
            "x = @get(1)\n"
        )
        assert detect({"src/Routes.jl": source}) == []
        found = detect({"src/Routes.jl": "using Oxygen\n" + source})
        assert summary(found) == [
            ("http", "oxygen", "GET /"),
            ("http", "oxygen", "POST /orders"),
            ("http", "oxygen", "DELETE /orders/{id}"),
        ]

    def test_genie_routes_default_to_get(self) -> None:
        source = (
            'route("/") do\n  "hi"\nend\n'
            'route("/orders", method = POST) do\nend\n'
            'route("/orders/:id", method=Genie.Router.DELETE, named = :gone) do\nend\n'
            "route(nope)\n"
        )
        assert detect({"routes.jl": source}) == []
        found = detect({"routes.jl": "using Genie, Genie.Router\n" + source})
        assert summary(found) == [
            ("http", "genie", "GET /"),
            ("http", "genie", "POST /orders"),
            ("http", "genie", "DELETE /orders/:id"),
        ]


class TestOCaml:
    def test_a_toplevel_unit_binding_is_the_program_entry_once_per_file(self) -> None:
        out = detect(
            {
                "bin/main.ml": 'let port = 8080\nlet () = print_endline "a"\nlet () = print_endline "b"\n',
                "bin/tool.ml": "let _ : unit =\n  ()\n",
                "lib/shop.ml": "let run () = ()\nlet nested () =\n  let () = run () in\n  ()\n",
            }
        )
        assert [(e.path, e.kind.value, e.framework, e.label, e.line) for e in out] == [
            ("bin/main.ml", "program", "ocaml", "let () =", 2),
            ("bin/tool.ml", "program", "ocaml", "let () =", 1),
        ]

    def test_dream_routes(self) -> None:
        source = (
            "let router =\n"
            "  Dream.router [\n"
            '    Dream.get "/orders/:id" show;\n'
            '    Dream.post "/orders" create;\n'
            '    Dream.delete "/orders/:id" remove;\n'
            '    Dream.get "no-slash" nope ]\n'
        )
        assert summary(detect({"lib/routes.ml": source})) == [
            ("http", "dream", "GET /orders/:id"),
            ("http", "dream", "POST /orders"),
            ("http", "dream", "DELETE /orders/:id"),
        ]

    def test_opium_routes_need_the_library(self) -> None:
        source = 'let app = App.empty |> App.get "/" index |> App.post "/orders" create\n'
        assert detect({"lib/app.ml": source}) == []
        found = detect({"lib/app.ml": "open Opium\n" + source})
        assert summary(found) == [("http", "opium", "GET /"), ("http", "opium", "POST /orders")]


class TestPerl:
    def test_a_perl_shebang_makes_a_script(self) -> None:
        out = detect(
            {
                "bin/tool.pl": "#!/usr/bin/env perl\nuse strict;\nprint 1;\n",
                "bin/shell.pl": "#!/bin/sh\nprint 1;\n",
                "lib/Shop.pm": "package Shop;\nsub f { 1 }\n1;\n",
            }
        )
        assert [(e.path, e.kind.value, e.framework, e.label, e.line) for e in out] == [
            ("bin/tool.pl", "program", "perl", "perl script", 1),
        ]

    def test_unless_caller_guards_a_modulino(self) -> None:
        guarded = "package Tool;\nsub run { 1 }\n__PACKAGE__->run(@ARGV) unless caller;\n1;\n"
        main = "sub main { 1 }\nexit main(@ARGV) unless caller;\n"
        out = detect({"lib/Tool.pm": guarded, "bin/m.pl": main, "lib/Plain.pm": "sub f { 1 }\n"})
        assert [(e.path, e.label, e.line) for e in out] == [
            ("bin/m.pl", "unless caller", 2),
            ("lib/Tool.pm", "unless caller", 3),
        ]

    def test_mojolicious_lite_routes(self) -> None:
        source = (
            "#!/usr/bin/env perl\n"
            "use Mojolicious::Lite -signatures;\n"
            "get '/' => sub ($c) { $c->render(text => 'hi') };\n"
            "post '/orders' => sub ($c) { };\n"
            "del '/orders/<id>' => sub ($c) { };\n"
            "any [qw(GET POST)] => '/echo/<#n>' => sub ($c) { };\n"
            "get 'no-slash' => sub ($c) { };\n"
            "app->start;\n"
        )
        found = [e for e in detect({"app.pl": source}) if e.kind is EntryKind.HTTP]
        assert summary(found) == [
            ("http", "mojolicious", "GET /"),
            ("http", "mojolicious", "POST /orders"),
            ("http", "mojolicious", "DELETE /orders/:id"),
            ("http", "mojolicious", "ANY /echo/:n"),
        ]

    def test_get_is_a_route_only_where_the_framework_is_used(self) -> None:
        assert detect({"lib/Q.pm": "package Q;\nget '/x' => sub { 1 };\n"}) == []

    def test_mojolicious_application_routes(self) -> None:
        source = (
            "package Shop;\nuse Mojo::Base 'Mojolicious', -signatures;\n"
            "sub startup ($self) {\n"
            "    my $r = $self->routes;\n"
            "    $r->get('/orders/<id>')->to('orders#show');\n"
            "    $r->post('/orders')->to('orders#create');\n"
            "    $self->helper(get => sub { 1 });\n"
            "}\n1;\n"
        )
        assert summary(detect({"lib/Shop.pm": source})) == [
            ("http", "mojolicious", "GET /orders/:id"),
            ("http", "mojolicious", "POST /orders"),
        ]
        # not an application: the same calls on something else are no routes
        other = source.replace("Mojo::Base 'Mojolicious'", "Mojo::Base 'Mojo::EventEmitter'")
        assert detect({"lib/Other.pm": other}) == []

    def test_dancer2_routes(self) -> None:
        source = (
            "package Shop::Routes;\nuse Dancer2;\n"
            "get '/orders/:id' => sub { };\n"
            "post '/orders' => sub { };\n"
            "del '/orders/:id' => sub { };\n"
            "any ['get', 'post'] => '/ping' => sub { };\n"
            "1;\n"
        )
        assert summary(detect({"lib/Shop/Routes.pm": source})) == [
            ("http", "dancer2", "GET /orders/:id"),
            ("http", "dancer2", "POST /orders"),
            ("http", "dancer2", "DELETE /orders/:id"),
            ("http", "dancer2", "ANY /ping"),
        ]

    def test_plackup_app_psgi(self) -> None:
        source = "use Plack::Builder;\nuse Shop::App;\n\nmy $app = Shop::App->new->to_app;\n"
        out = detect({"app.psgi": source, "lib/Shop/App.pm": "package Shop::App;\n1;\n"})
        assert [(e.path, e.kind.value, e.framework, e.label, e.line) for e in out] == [
            ("app.psgi", "http", "plack", "plackup app.psgi", 4)
        ]


class TestZig:
    def test_a_public_main_is_the_program_entry(self) -> None:
        out = detect(
            {
                "src/main.zig": "pub fn main() !void {}\n",
                "src/lib.zig": "fn main() void {}\n",
                "build.zig": "pub fn build(b: *std.Build) void {}\n",
            }
        )
        assert [(e.path, e.kind.value, e.framework, e.label) for e in out] == [
            ("src/main.zig", "program", "zig", "fn main")
        ]

    def test_httpz_routes_need_the_import(self) -> None:
        source = (
            'router.get("/", index, .{});\n'
            'router.post("/orders", create, .{});\n'
            'router.get("/orders/:id", show, .{});\n'
            'router.all("/ping", ping, .{});\n'
            'cache.get("not a path");\n'
        )
        assert detect({"src/routes.zig": source}) == []
        found = detect({"src/routes.zig": 'const httpz = @import("httpz");\n' + source})
        assert summary(found) == [
            ("http", "httpz", "GET /"),
            ("http", "httpz", "POST /orders"),
            ("http", "httpz", "GET /orders/:id"),
            ("http", "httpz", "ANY /ping"),
        ]


class TestElixir:
    def test_application_mix_task_and_main(self) -> None:
        out = detect(
            {
                "lib/app.ex": (
                    "defmodule Shop.Application do\n  use Application\n"
                    "  def start(_t, _a), do: :ok\nend\n"
                ),
                "lib/mix/tasks/shop.report.ex": (
                    "defmodule Mix.Tasks.Shop.Report do\n  use Mix.Task\n"
                    "  def run(_args), do: :ok\nend\n"
                ),
                "lib/cli.ex": "defmodule Shop.CLI do\n  def main(args), do: args\nend\n",
                "lib/plain.ex": "defmodule Shop.Plain do\n  def start(a), do: a\nend\n",
            }
        )
        assert summary(out) == [
            ("program", "elixir", "application Shop.Application"),
            ("program", "elixir", "Shop.CLI.main"),
            ("cli", "mix", "mix shop.report"),
        ]

    def test_phoenix_routes_use_scope_prefixes_and_resources(self) -> None:
        router = (
            "defmodule ShopWeb.Router do\n"
            "  use ShopWeb, :router\n"
            "  pipeline :api do\n"
            '    plug :accepts, ["json"]\n'
            "  end\n"
            '  get "/health", HealthController, :show\n'
            '  scope "/api", ShopWeb do\n'
            '    post "/orders", OrderController, :create\n'
            '    scope "/v2" do\n'
            '      get "/orders/:id", OrderController, :show\n'
            "    end\n"
            '    resources "/items", ItemController, only: [:index, :update]\n'
            '    live "/dashboard", DashboardLive\n'
            "  end\n"
            '  delete "/after", AfterController, :delete\n'
            "end\n"
        )
        found = detect({"lib/shop_web/router.ex": router})
        assert summary(found) == [
            ("http", "phoenix", "GET /health"),
            ("http", "phoenix", "POST /api/orders"),
            ("http", "phoenix", "GET /api/v2/orders/:id"),
            ("http", "phoenix", "GET /api/items"),
            ("http", "phoenix", "PATCH /api/items/:id"),
            ("http", "phoenix", "PUT /api/items/:id"),
            ("http", "phoenix", "GET /api/dashboard"),
            ("http", "phoenix", "DELETE /after"),
        ]

    def test_routes_need_the_router_macro(self) -> None:
        text = 'defmodule A do\n  get "/x", C, :a\nend\n'
        assert detect({"lib/a.ex": text}) == []

    def test_plug_router_blocks(self) -> None:
        text = (
            "defmodule Shop.Api do\n  use Plug.Router\n  plug :match\n"
            '  get "/orders/:id" do\n    send_resp(conn, 200, "ok")\n  end\n'
            '  post "/orders" do\n    send_resp(conn, 201, "ok")\n  end\nend\n'
        )
        assert summary(detect({"lib/api.ex": text})) == [
            ("http", "plug", "GET /orders/:id"),
            ("http", "plug", "POST /orders"),
        ]


class TestScala:
    def test_main_shapes(self) -> None:
        out = detect(
            {
                "A.scala": "object A extends App {\n  println(1)\n}\n",
                "B.scala": "object B {\n  def main(args: Array[String]): Unit = ()\n}\n",
                "C.scala": "@main def run(): Unit = ()\n",
                "D.scala": "object D extends IOApp.Simple {\n  def run = IO.unit\n}\n",
                "E.scala": "class E extends App\n",
                "F.scala": "object F {\n  def main(n: Int): Unit = ()\n}\n",
            }
        )
        assert summary(out) == [
            ("program", "scala", "object A"),
            ("program", "scala", "def main"),
            ("program", "scala", "@main"),
            ("program", "scala", "object D"),
        ]

    def test_http4s_routes_need_the_import(self) -> None:
        source = (
            "val r = HttpRoutes.of[IO] {\n"
            '  case GET -> Root / "orders" / LongVar(id) => Ok()\n'
            '  case req @ POST -> Root / "orders" / "bulk" => Ok()\n'
            '  case GET -> Root / "users" / name if name.nonEmpty => Ok()\n'
            "}\n"
        )
        found = detect({"R.scala": "import org.http4s.HttpRoutes\n" + source})
        assert summary(found) == [
            ("http", "http4s", "GET /orders/{id}"),
            ("http", "http4s", "POST /orders/bulk"),
            ("http", "http4s", "GET /users/{name}"),
        ]
        assert detect({"R.scala": source}) == []

    def test_scalatra_routes_need_the_import(self) -> None:
        source = 'class S extends ScalatraServlet {\n  get("/orders/:id") {\n    1\n  }\n  post("/orders") {\n    2\n  }\n}\n'
        found = detect({"S.scala": "import org.scalatra._\n" + source})
        assert summary(found) == [
            ("http", "scalatra", "GET /orders/:id"),
            ("http", "scalatra", "POST /orders"),
        ]
        assert detect({"S.scala": source}) == []


class TestKotlin:
    def test_top_level_main(self) -> None:
        out = detect(
            {
                "App.kt": "fun main(args: Array<String>) {\n}\n",
                "Util.kt": "class C {\n    fun main() {}\n}\n",
            }
        )
        assert summary(out) == [("program", "kotlin", "fun main")]

    def test_ktor_routes_need_the_import(self) -> None:
        source = 'fun Application.m() {\n    routing {\n        get("/a") {\n        }\n    }\n}\n'
        found = detect({"R.kt": "import io.ktor.server.routing.*\n" + source})
        assert summary(found) == [("http", "ktor", "GET /a")]
        assert detect({"R.kt": source}) == []

    def test_spring_controllers_in_kotlin(self) -> None:
        out = detect(
            {
                "C.kt": """
                import org.springframework.web.bind.annotation.*

                @RestController
                @RequestMapping("/orders")
                class C {
                    @GetMapping("/{id}")
                    fun find(id: Long): Int {
                        return 1
                    }
                }
                """
            }
        )
        assert summary(out) == [("http", "spring", "GET /orders/{id}")]


class TestPhp:
    def test_index_php_only_at_a_web_root(self) -> None:
        out = detect(
            {"public/index.php": "<?php\n", "app/index.php": "<?php\n", "index.php": "<?php\n"}
        )
        assert [(e.path, e.label) for e in out] == [
            ("index.php", "web entry index.php"),
            ("public/index.php", "web entry index.php"),
        ]

    def test_swift_main_attribute_and_main_swift_script(self) -> None:
        out = detect(
            {
                "Sources/App/App.swift": "@main\nstruct Shop: App {\n    var body: some Scene { x }\n}\n",
                "Sources/Tool/main.swift": "print(1)\n",
                "Sources/Lib/Lib.swift": "struct Lib {}\n",
            }
        )
        assert [(e.path, e.line, e.label) for e in out] == [
            ("Sources/App/App.swift", 1, "@main"),
            ("Sources/Tool/main.swift", 1, "main.swift"),
        ]

    def test_vapor_routes_need_the_vapor_import_and_join_path_components(self) -> None:
        source = (
            "func routes(_ app: Application) {\n"
            '    app.get("orders", ":id") { req in 1 }\n'
            '    app.post("orders", use: create)\n'
            "    app.delete(use: wipe)\n"
            "}\n"
        )
        out = detect({"routes.swift": "import Vapor\n" + source})
        assert summary(out) == [
            ("http", "vapor", "GET /orders/:id"),
            ("http", "vapor", "POST /orders"),
            ("http", "vapor", "DELETE /"),
        ]
        assert detect({"routes.swift": source}) == []

    def test_ruby_main_guard(self) -> None:
        out = detect(
            {
                "lib/tool.rb": "def run; end\n\nif __FILE__ == $0\n  run\nend\n",
                "lib/lib.rb": "def f; end\n",
            }
        )
        assert [(e.path, e.line, e.label) for e in out] == [("lib/tool.rb", 3, "__FILE__ guard")]

    def test_sinatra_routes_need_the_sinatra_require(self) -> None:
        source = "get '/a' do\n  1\nend\npost \"/b\" do\n  2\nend\n"
        out = detect({"app.rb": "require 'sinatra'\n" + source})
        assert summary(out) == [("http", "sinatra", "GET /a"), ("http", "sinatra", "POST /b")]
        assert detect({"app.rb": source}) == []

    def test_rails_routes_cover_verbs_and_resources(self) -> None:
        out = detect(
            {
                "config/routes.rb": """\
                Rails.application.routes.draw do
                  get "/health", to: "health#show"
                  post '/orders', to: 'orders#create'
                  resources :users, only: %i[index show]
                  resources :posts, except: [:edit, :new, :update, :destroy, :show]
                  resource :profile, only: :show
                end
                """,
                "app/other.rb": "get '/not-a-route'\n",
            }
        )
        assert summary(out) == [
            ("http", "rails", "GET /health"),
            ("http", "rails", "POST /orders"),
            ("http", "rails", "GET /users"),
            ("http", "rails", "GET /users/:id"),
            ("http", "rails", "GET /posts"),
            ("http", "rails", "POST /posts"),
            ("http", "rails", "GET /profile"),
        ]

    def test_laravel_routes_need_the_facade_import(self) -> None:
        source = "Route::get('/a', fn() => 1);\nRoute::any('/b', fn() => 1);\n"
        found = detect(
            {"routes/web.php": "<?php\nuse Illuminate\\Support\\Facades\\Route;\n" + source}
        )
        assert summary(found) == [("http", "laravel", "GET /a"), ("http", "laravel", "ANY /b")]
        assert detect({"routes/web.php": "<?php\n" + source}) == []

    def test_symfony_attribute_routes_combine_class_and_method(self) -> None:
        out = detect(
            {
                "src/C.php": """<?php
                use Symfony\\Component\\Routing\\Attribute\\Route;

                #[Route('/orders')]
                class C
                {
                    #[Route('/{id}', methods: ['GET', 'HEAD'])]
                    public function show() {}

                    #[Route('/new')]
                    public function create() {}

                    public function helper() {}
                }
                """
            }
        )
        assert summary(out) == [
            ("http", "symfony", "GET/HEAD /orders/{id}"),
            ("http", "symfony", "ANY /orders/new"),
        ]

    def test_cpp_main_is_the_program_entry(self) -> None:
        out = detect(
            {
                "src/main.cpp": "#include <cstdio>\nint main(int argc, char** argv) { return 0; }\n",
                "src/lib.cpp": "int helper() { return 1; }\n",
                "src/tool.c": "int main(void) { return 0; }\n",
            }
        )
        assert [(e.path, e.line, e.label) for e in out] == [
            ("src/main.cpp", 2, "int main"),
            ("src/tool.c", 1, "int main"),
        ]

    def test_crow_routes_default_to_get_and_list_their_methods(self) -> None:
        source = (
            '#include "crow.h"\n'
            "int main() {\n"
            "  crow::SimpleApp app;\n"
            '  CROW_ROUTE(app, "/orders/<int>")([](int id) { return 1; });\n'
            '  CROW_ROUTE(app, "/orders").methods(crow::HTTPMethod::POST, "GET"_method)(create);\n'
            "}\n"
        )
        out = detect({"main.cpp": source})
        assert [e for e in summary(out) if e[0] == "http"] == [
            ("http", "crow", "GET /orders/<int>"),
            ("http", "crow", "GET /orders"),
            ("http", "crow", "POST /orders"),
        ]
        plain = detect({"main.cpp": "int main() { return 0; }\n"})
        assert [e.kind.value for e in plain] == ["program"]

    def test_httplib_routes_need_the_header_and_accept_raw_strings(self) -> None:
        source = (
            '#include "httplib.h"\n'
            "void serve(httplib::Server& svr) {\n"
            '  svr.Get("/health", health);\n'
            '  svr.Post(R"(/orders/(\\d+))", create);\n'
            "}\n"
        )
        out = detect({"serve.cpp": source})
        assert [e for e in summary(out) if e[0] == "http"] == [
            ("http", "cpp-httplib", "GET /health"),
            ("http", "cpp-httplib", "POST /orders/(\\d+)"),
        ]


class TestShell:
    def test_a_shell_shebang_makes_a_script_and_a_library_is_left_alone(self) -> None:
        out = detect(
            {
                "bin/a.sh": "#!/usr/bin/env bash\nset -e\nmain() { :; }\n",
                "bin/b.sh": "#!/bin/sh\necho hi\n",
                "bin/c.sh": "#!/usr/bin/env zsh\necho hi\n",
                "bin/d.sh": "#!/usr/bin/env python3\nprint(1)\n",
                "lib/log.sh": "log() { echo hi; }\n",
            }
        )
        assert [(e.path, e.kind.value, e.framework, e.label, e.line) for e in out] == [
            ("bin/a.sh", "program", "shell", "shell script", 1),
            ("bin/b.sh", "program", "shell", "shell script", 1),
            ("bin/c.sh", "program", "shell", "shell script", 1),
        ]

    def test_the_run_directly_guard_makes_a_script_of_a_sourced_file(self) -> None:
        guarded = 'f() { :; }\nif [[ "${BASH_SOURCE[0]}" == "$0" ]]; then\n  f\nfi\n'
        plain = 'f() { :; }\n[ "${BASH_SOURCE}" = "${0}" ] && f\n'
        out = detect({"lib/tool.sh": guarded, "lib/other.sh": plain, "lib/none.sh": "f() { :; }\n"})
        assert [(e.path, e.label, e.line) for e in out] == [
            ("lib/other.sh", "run directly guard", 2),
            ("lib/tool.sh", "run directly guard", 2),
        ]


class TestFSharp:
    def test_the_entry_point_attribute_marks_the_program(self) -> None:
        source = (
            "module Shop.Program\n\nlet helper x = x\n\n[<EntryPoint>]\nlet main argv =\n    0\n"
        )
        out = detect({"src/Program.fs": source, "src/Lib.fs": "module Lib\nlet main x = x\n"})
        assert [(e.path, e.kind.value, e.framework, e.label, e.line, e.symbol) for e in out] == [
            ("src/Program.fs", "program", "fsharp", "[<EntryPoint>]", 6, "main")
        ]

    def test_giraffe_routes_with_typed_holes(self) -> None:
        source = (
            "open Giraffe\n\n"
            "let webApp =\n"
            "    choose [\n"
            '        GET >=> route "/health" >=> text "ok"\n'
            '        POST >=> route "/orders" >=> create\n'
            '        GET >=> routef "/orders/%i/lines/%s" show\n'
            '        DELETE >=> routeCi "orders" >=> remove\n'
            "    ]\n"
        )
        assert summary(detect({"Program.fs": source})) == [
            ("http", "giraffe", "GET /health"),
            ("http", "giraffe", "POST /orders"),
            ("http", "giraffe", "GET /orders/{int}/lines/{string}"),
            ("http", "giraffe", "DELETE /orders"),
        ]

    def test_giraffe_routes_need_the_import(self) -> None:
        source = 'let webApp = GET >=> route "/health" >=> text "ok"\n'
        assert detect({"Program.fs": source}) == []

    def test_saturn_and_falco_route_lists(self) -> None:
        saturn = (
            "open Saturn\n\n"
            "let api =\n"
            "    router {\n"
            '        get "/orders" list\n'
            '        post "/orders" create\n'
            '        getf "/orders/%i" show\n'
            "    }\n"
        )
        falco = 'open Falco\n\nlet endpoints = [\n    get "/health" ok\n    delete "/orders/{id}" remove\n]\n'
        out = detect({"Saturn.fs": saturn, "Falco.fs": falco})
        assert [(e.framework, e.label) for e in out] == [
            ("falco", "GET /health"),
            ("falco", "DELETE /orders/{id}"),
            ("saturn", "GET /orders"),
            ("saturn", "POST /orders"),
            ("saturn", "GET /orders/{int}"),
        ]

    def test_route_lookalikes_without_the_framework_are_ignored(self) -> None:
        assert detect({"Other.fs": 'open System\n\nlet x =\n    get "/health" ok\n'}) == []
