"""Entry-point detectors. Each one is a small rule: a language/import gate plus a signature."""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from codetour.entry.context import FileView
from codetour.entry.models import EntryKind, EntryPoint
from codetour.parse.models import Symbol, SymbolKind
from codetour.scan.languages import Language

JS_LANGS = frozenset({Language.TYPESCRIPT, Language.JAVASCRIPT})
JVM_LANGS = frozenset({Language.JAVA, Language.KOTLIN})


_SWIFT_APP_ATTRS = frozenset({"main", "UIApplicationMain", "NSApplicationMain"})


def swift_main(view: FileView) -> Iterator[EntryPoint]:
    """``@main`` types (SwiftUI ``App``, command-line tools, Vapor) and ``main.swift`` scripts."""
    if view.parse.language is not Language.SWIFT:
        return
    for sym in view.parse.symbols:
        if sym.parent is None and any(d in _SWIFT_APP_ATTRS for d in sym.decorators):
            label = "@main" if "main" in sym.decorators else f"@{sym.decorators[0]}"
            yield _entry(
                view,
                "swift_main",
                EntryKind.PROGRAM,
                "swift",
                sym.start_line,
                label,
                sym.qualified_name,
            )
    if view.path.rsplit("/", 1)[-1] == "main.swift":
        yield _entry(view, "swift_main", EntryKind.PROGRAM, "swift", 1, "main.swift")


_VAPOR_ROUTE = re.compile(
    r"""\b\w+\s*\.\s*(?P<verb>get|post|put|delete|patch)\s*\((?P<args>(?:\s*"[^"]*"\s*,?)*)"""
    r"""(?:\s*\)\s*\{|\s*use\s*:)"""
)
_VAPOR_GROUP = re.compile(r"""\.grouped?\s*\(((?:\s*"[^"]*"\s*,?)+)\)""")


def _swift_path(args: str) -> str:
    return _join("", "/".join(re.findall(r'"([^"]*)"', args)))


def vapor_routes(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.SWIFT or not view.imports("Vapor"):
        return
    group = _VAPOR_GROUP.search(view.text)
    base = _swift_path(group.group(1)) if group else ""
    for m, line in view.finditer(_VAPOR_ROUTE):
        tail = _swift_path(m["args"])
        path = _join(base, tail) if base else tail
        yield _entry(view, "vapor", EntryKind.HTTP, "vapor", line, f"{m['verb'].upper()} {path}")


def cpp_main(view: FileView) -> Iterator[EntryPoint]:
    """``int main(...)`` of a C or C++ program (``wmain`` and ``WinMain`` are not detected)."""
    if view.parse.language is not Language.CPP:
        return
    for sym in _top_level(view, "main"):
        yield _entry(
            view,
            "cpp_main",
            EntryKind.PROGRAM,
            "cpp",
            sym.start_line,
            "int main",
            sym.qualified_name,
        )


_CROW_ROUTE = re.compile(
    r"""\bCROW_ROUTE\s*\(\s*\w+\s*,\s*"(?P<path>[^"]*)"\s*\)(?P<rest>[^;{]*)"""
)
_CROW_VERB = re.compile(r"HTTPMethod::(\w+)|\b(GET|POST|PUT|DELETE|PATCH)\b")
_HTTPLIB_ROUTE = re.compile(
    r"""\b\w+\s*(?:\.|->)\s*(?P<verb>Get|Post|Put|Delete|Patch)\s*\(\s*
        (?:R"\((?P<raw>.*?)\)"|"(?P<path>[^"]*)")""",
    re.VERBOSE,
)


def _includes(view: FileView, *headers: str) -> bool:
    """True when the file ``#include``s one of ``headers`` (matched by file name)."""
    return any(m.strip("<>").rsplit("/", 1)[-1] in headers for m in view.modules)


def crow_routes(view: FileView) -> Iterator[EntryPoint]:
    """Crow ``CROW_ROUTE(app, "/path").methods(...)``; the default method is GET."""
    if view.parse.language is not Language.CPP:  # the macro name is distinctive; no include test
        return
    for m, line in view.finditer(_CROW_ROUTE):
        verbs = [a or b for a, b in _CROW_VERB.findall(m["rest"])] or ["GET"]
        for verb in dict.fromkeys(v.upper() for v in verbs):
            yield _entry(
                view, "crow", EntryKind.HTTP, "crow", line, f"{verb} {_join('', m['path'])}"
            )


def httplib_routes(view: FileView) -> Iterator[EntryPoint]:
    """cpp-httplib ``svr.Get("/path", handler)`` registrations."""
    if view.parse.language is not Language.CPP or not _includes(view, "httplib.h"):
        return
    for m, line in view.finditer(_HTTPLIB_ROUTE):
        path = m["path"] if m["path"] is not None else m["raw"]
        yield _entry(
            view, "httplib", EntryKind.HTTP, "cpp-httplib", line, f"{m['verb'].upper()} {path}"
        )


@dataclass(frozen=True)
class Detector:
    name: str
    run: Callable[[FileView], Iterator[EntryPoint]]


def _entry(
    view: FileView,
    detector: str,
    kind: EntryKind,
    framework: str,
    line: int,
    label: str,
    symbol: str | None = None,
) -> EntryPoint:
    return EntryPoint(
        kind=kind,
        framework=framework,
        path=view.path,
        line=line,
        label=label,
        symbol=symbol,
        detector=detector,
    )


def _first_string(text: str) -> str | None:
    match = re.search(r"""["']([^"']*)["']""", text)
    return match.group(1) if match else None


def _join(base: str, tail: str) -> str:
    joined = "/" + "/".join(p for p in (base.strip("/"), tail.strip("/")) if p)
    return joined


# ---------------------------------------------------------------- program entries

_PY_MAIN = re.compile(r"""^if\s+__name__\s*==\s*["']__main__["']\s*:""", re.MULTILINE)


def python_main(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.PYTHON:
        return
    if posixpath.basename(view.path) == "__main__.py":
        yield _entry(view, "python_main", EntryKind.PROGRAM, "python", 1, "python -m entry")
        return
    for _, line in view.finditer(_PY_MAIN):
        yield _entry(view, "python_main", EntryKind.PROGRAM, "python", line, "__main__ guard")


def _top_level(view: FileView, name: str) -> Iterator[Symbol]:
    for sym in view.parse.symbols:
        if sym.kind is SymbolKind.FUNCTION and sym.qualified_name == name:
            yield sym


def go_main(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.GO or not re.search(
        r"^package\s+main\b", view.text, re.M
    ):
        return
    for sym in _top_level(view, "main"):
        yield _entry(
            view,
            "go_main",
            EntryKind.PROGRAM,
            "go",
            sym.start_line,
            "func main",
            sym.qualified_name,
        )


def rust_main(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.RUST:
        return
    name = posixpath.basename(view.path)
    if name != "main.rs" and "/bin/" not in "/" + view.path:
        return
    for sym in _top_level(view, "main"):
        yield _entry(
            view,
            "rust_main",
            EntryKind.PROGRAM,
            "rust",
            sym.start_line,
            "fn main",
            sym.qualified_name,
        )


def java_main(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.JAVA:
        return
    for sym in view.parse.symbols:
        if (
            sym.kind is SymbolKind.METHOD
            and sym.name == "main"
            and "static" in sym.signature
            and "String" in sym.signature
        ):
            yield _entry(
                view,
                "java_main",
                EntryKind.PROGRAM,
                "java",
                sym.start_line,
                "static void main",
                sym.qualified_name,
            )


def _uses_namespace(view: FileView, *roots: str) -> bool:
    """True when a PHP ``use`` statement imports from one of the namespaces (or below them)."""
    return any(m == root or m.startswith(root + "\\") for m in view.modules for root in roots)


def php_index(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.PHP or posixpath.basename(view.path) != "index.php":
        return
    directory = posixpath.dirname(view.path)
    if directory.rsplit("/", 1)[-1] in ("", "public", "public_html", "web", "www"):
        yield _entry(view, "php_index", EntryKind.PROGRAM, "php", 1, "web entry index.php")


_LARAVEL_ROUTE = re.compile(
    r"""\bRoute\s*::\s*(?P<verb>get|post|put|delete|patch|any)\(\s*['"](?P<path>[^'"]*)['"]"""
)
_METHODS_ARG = re.compile(r"methods\s*:\s*\[([^\]]*)\]")


def laravel_routes(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.PHP or not _uses_namespace(
        view, "Illuminate\\Support\\Facades", "Illuminate\\Routing"
    ):
        return
    for m, line in view.finditer(_LARAVEL_ROUTE):
        verb = "ANY" if m["verb"] == "any" else m["verb"].upper()
        yield _entry(
            view, "laravel", EntryKind.HTTP, "laravel", line, f"{verb} {_join('', m['path'])}"
        )


def symfony_routes(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.PHP or not _uses_namespace(
        view, "Symfony\\Component\\Routing"
    ):
        return
    for cls in view.parse.symbols:
        if cls.kind is not SymbolKind.CLASS:
            continue
        base = ""
        for d in cls.decorators:
            m = _DECO.match(d)
            if m and m["name"] == "Route":
                base = _first_string(m["args"] or "") or ""
        for sym in view.parse.symbols:
            if sym.kind is not SymbolKind.METHOD or sym.parent != cls.qualified_name:
                continue
            for d in sym.decorators:
                m = _DECO.match(d)
                if not m or m["name"] != "Route":
                    continue
                args = m["args"] or ""
                verbs = _METHODS_ARG.search(args)
                names = re.findall(r"""['"](\w+)['"]""", verbs.group(1)) if verbs else []
                verb = "/".join(n.upper() for n in names) or "ANY"
                yield _entry(
                    view,
                    "symfony",
                    EntryKind.HTTP,
                    "symfony",
                    sym.start_line,
                    f"{verb} {_join(base, _first_string(args) or '')}",
                    sym.qualified_name,
                )


_RUBY_MAIN = re.compile(r"^if\s+__FILE__\s*==\s*(?:\$0|\$PROGRAM_NAME)\b", re.MULTILINE)


def ruby_main(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.RUBY:
        return
    for _, line in view.finditer(_RUBY_MAIN):
        yield _entry(view, "ruby_main", EntryKind.PROGRAM, "ruby", line, "__FILE__ guard")


_SINATRA_ROUTE = re.compile(
    r"""^[ \t]*(?P<verb>get|post|put|delete|patch)\s*\(?\s*['"](?P<path>[^'"]*)['"]""",
    re.MULTILINE,
)


def sinatra_routes(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.RUBY or not view.imports("sinatra"):
        return
    for m, line in view.finditer(_SINATRA_ROUTE):
        yield _entry(
            view,
            "sinatra",
            EntryKind.HTTP,
            "sinatra",
            line,
            f"{m['verb'].upper()} {_join('', m['path'])}",
        )


_RAILS_VERB = re.compile(
    r"""^[ \t]*(?P<verb>get|post|put|patch|delete)\s+\(?\s*['"]?(?P<path>[\w/:.*-]+)['"]?""",
    re.MULTILINE,
)
_RAILS_RESOURCES = re.compile(
    r"^[ \t]*(?P<kind>resources|resource)\s+:(?P<name>\w+)(?P<opts>[^\n]*)", re.MULTILINE
)
_RESOURCE_ACTIONS: tuple[tuple[str, str, str], ...] = (
    ("index", "GET", ""),
    ("create", "POST", ""),
    ("new", "GET", "/new"),
    ("show", "GET", "/:id"),
    ("edit", "GET", "/:id/edit"),
    ("update", "PATCH", "/:id"),
    ("destroy", "DELETE", "/:id"),
)
_SYMBOL_LIST = re.compile(r"(only|except)\s*(?:=>|:)\s*(%[iw]?\[[^\]]*\]|\[[^\]]*\]|:\w+)")


def _action_names(opts: str, key: str) -> set[str] | None:
    for m in _SYMBOL_LIST.finditer(opts):
        if m.group(1) == key:
            return set(re.findall(r"\w+", m.group(2)))
    return None


def rails_routes(view: FileView) -> Iterator[EntryPoint]:
    """Routes declared in ``config/routes.rb`` (``get``/``post`` lines and ``resources``)."""
    if view.parse.language is not Language.RUBY or not view.path.endswith("config/routes.rb"):
        return
    for m, line in view.finditer(_RAILS_VERB):
        yield _entry(
            view,
            "rails",
            EntryKind.HTTP,
            "rails",
            line,
            f"{m['verb'].upper()} {_join('', m['path'])}",
        )
    for m, line in view.finditer(_RAILS_RESOURCES):
        opts = m["opts"]
        only, except_ = _action_names(opts, "only"), _action_names(opts, "except")
        singular = m["kind"] == "resource"
        for action, verb, suffix in _RESOURCE_ACTIONS:
            if only is not None and action not in only:
                continue
            if except_ is not None and action in except_:
                continue
            if singular and action == "index":
                continue
            path = f"/{m['name']}" + (suffix.replace("/:id", "", 1) if singular else suffix)
            yield _entry(view, "rails", EntryKind.HTTP, "rails", line, f"{verb} {path}")


def kotlin_main(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.KOTLIN:
        return
    for sym in _top_level(view, "main"):
        yield _entry(
            view,
            "kotlin_main",
            EntryKind.PROGRAM,
            "kotlin",
            sym.start_line,
            "fun main",
            sym.qualified_name,
        )


_KTOR_ROUTE = re.compile(
    r"""\b(?P<verb>get|post|put|delete|patch)\(\s*"(?P<path>[^"]*)"\s*\)\s*\{"""
)


def ktor_routes(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.KOTLIN or not view.imports("io.ktor"):
        return
    for m, line in view.finditer(_KTOR_ROUTE):
        yield _entry(
            view,
            "ktor",
            EntryKind.HTTP,
            "ktor",
            line,
            f"{m['verb'].upper()} {_join('', m['path'])}",
        )


def scala_main(view: FileView) -> Iterator[EntryPoint]:
    """``object X extends App``, ``def main(args: Array[String])`` in an object, ``@main def``."""
    if view.parse.language is not Language.SCALA:
        return
    for sym in view.parse.symbols:
        if sym.kind is SymbolKind.CLASS and re.search(
            r"\bextends\s+(?:App|IOApp(?:\.Simple)?|ZIOAppDefault)\b", sym.signature
        ):
            if sym.signature.startswith("object "):
                yield _entry(
                    view,
                    "scala_main",
                    EntryKind.PROGRAM,
                    "scala",
                    sym.start_line,
                    f"object {sym.name}",
                    sym.qualified_name,
                )
        elif "main" in sym.decorators or (
            sym.name == "main"
            and sym.kind is SymbolKind.METHOD
            and re.search(r"\(\s*\w+\s*:\s*Array\[String\]", sym.signature)
        ):
            yield _entry(
                view,
                "scala_main",
                EntryKind.PROGRAM,
                "scala",
                sym.start_line,
                "@main" if "main" in sym.decorators else "def main",
                sym.qualified_name,
            )


_HTTP4S_ROUTE = re.compile(
    r"""\bcase\s+(?:\w+\s*@\s*)?(?P<verb>GET|POST|PUT|DELETE|PATCH)\s*->\s*Root(?P<path>[^=\n]*?)(?:\s+if\b[^=\n]*)?=>"""
)
_SCALATRA_ROUTE = re.compile(
    r"""^\s*(?P<verb>get|post|put|delete|patch)\s*\(\s*"(?P<path>[^"]*)"\s*\)""", re.MULTILINE
)


def _http4s_path(raw: str) -> str:
    """``/ "orders" / LongVar(id)`` becomes ``/orders/{id}``; ``/ id`` is a bare variable."""
    parts: list[str] = []
    for segment in raw.split("/")[1:]:
        segment = segment.strip()
        literal = re.fullmatch(r'"([^"]*)"', segment)
        extractor = re.fullmatch(r"\w+\((\w+)\)", segment)
        if literal:
            parts.append(literal.group(1))
        elif extractor:
            parts.append("{" + extractor.group(1) + "}")
        elif re.fullmatch(r"\w+", segment):
            parts.append("{" + segment + "}")
    return "/" + "/".join(parts)


def http4s_routes(view: FileView) -> Iterator[EntryPoint]:
    """http4s ``case GET -> Root / "orders" / LongVar(id) =>`` route patterns."""
    if view.parse.language is not Language.SCALA or not view.imports("org.http4s"):
        return
    for m, line in view.finditer(_HTTP4S_ROUTE):
        yield _entry(
            view,
            "http4s",
            EntryKind.HTTP,
            "http4s",
            line,
            f"{m['verb']} {_http4s_path(m['path'])}",
        )


def scalatra_routes(view: FileView) -> Iterator[EntryPoint]:
    """Scalatra ``get("/orders/:id") { ... }`` route blocks."""
    if view.parse.language is not Language.SCALA or not view.imports("org.scalatra"):
        return
    for m, line in view.finditer(_SCALATRA_ROUTE):
        yield _entry(
            view,
            "scalatra",
            EntryKind.HTTP,
            "scalatra",
            line,
            f"{m['verb'].upper()} {_join('', m['path'])}",
        )


_EX_USE = re.compile(r"^[ \t]*use\s+(?P<module>[\w.]+)", re.MULTILINE)
_EX_MODULE = re.compile(r"^[ \t]*defmodule\s+(?P<name>[\w.]+)", re.MULTILINE)
_EX_ROUTE = re.compile(
    r"""^[ \t]*(?P<verb>get|post|put|patch|delete|head|options)\s+\(?\s*"(?P<path>[^"]*)\"""",
    re.MULTILINE,
)
_EX_LIVE = re.compile(r"""^[ \t]*live\s+\(?\s*"(?P<path>[^"]*)\"""", re.MULTILINE)
_EX_RESOURCES = re.compile(
    r"""^[ \t]*resources\s+\(?\s*"(?P<path>[^"]*)"(?P<opts>[^\n]*)""", re.MULTILINE
)
_EX_SCOPE = re.compile(r"""^[ \t]*scope\s+\(?\s*"(?P<path>[^"]*)\"""")
_EX_RESOURCE_ACTIONS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("index", ("GET",), ""),
    ("new", ("GET",), "/new"),
    ("create", ("POST",), ""),
    ("show", ("GET",), "/:id"),
    ("edit", ("GET",), "/:id/edit"),
    ("update", ("PATCH", "PUT"), "/:id"),
    ("delete", ("DELETE",), "/:id"),
)
_EX_ATOM_LIST = re.compile(r"(only|except):\s*\[([^\]]*)\]")


def _ex_module_symbol(view: FileView, function: str) -> Symbol | None:
    for sym in view.parse.symbols:
        if (
            sym.name == function
            and sym.kind is SymbolKind.METHOD
            and sym.parent
            and "." not in sym.parent
        ):
            return sym
    return None


def _ex_module_name(view: FileView, last_segment: str | None) -> str:
    """The full name of the module a symbol's parent refers to (``Shop.Application``)."""
    for m in _EX_MODULE.finditer(view.text):
        if m["name"].rsplit(".", 1)[-1] == last_segment:
            return m["name"]
    return last_segment or ""


def elixir_main(view: FileView) -> Iterator[EntryPoint]:
    """``use Application`` with ``start/2``, ``use Mix.Task`` with ``run/1``, and ``main/1``."""
    if view.parse.language is not Language.ELIXIR:
        return
    uses = {m["module"] for m in _EX_USE.finditer(view.text)}
    if "Application" in uses and (start := _ex_module_symbol(view, "start")) is not None:
        yield _entry(
            view,
            "elixir_main",
            EntryKind.PROGRAM,
            "elixir",
            start.start_line,
            f"application {_ex_module_name(view, start.parent)}",
            start.qualified_name,
        )
    if "Mix.Task" in uses and (run := _ex_module_symbol(view, "run")) is not None:
        module = _EX_MODULE.search(view.text)
        task = module["name"].removeprefix("Mix.Tasks.") if module else str(run.parent)
        parts = [re.sub(r"(?<!^)(?=[A-Z])", "_", p).lower() for p in task.split(".")]
        yield _entry(
            view,
            "elixir_main",
            EntryKind.CLI,
            "mix",
            run.start_line,
            f"mix {'.'.join(parts)}",
            run.qualified_name,
        )
    elif (main := _ex_module_symbol(view, "main")) is not None and view.path.endswith(".ex"):
        yield _entry(
            view,
            "elixir_main",
            EntryKind.PROGRAM,
            "elixir",
            main.start_line,
            f"{_ex_module_name(view, main.parent)}.main",
            main.qualified_name,
        )


def _ex_scoped_routes(view: FileView) -> Iterator[tuple[int, str, str]]:
    """Route lines as ``(line, verb, path)`` with the enclosing ``scope`` prefixes applied.

    Blocks are tracked by counting ``do`` openers against ``end`` lines; only ``scope`` blocks
    contribute a path prefix.
    """
    stack: list[str] = []
    for number, text in enumerate(view.text.splitlines(), start=1):
        stripped = text.split("#", 1)[0].rstrip()
        if re.search(r"\bdo$", stripped):
            scope = _EX_SCOPE.match(stripped)
            stack.append(scope["path"] if scope else "")
        elif re.fullmatch(r"\s*end\b.*", stripped) and stack:
            stack.pop()
            continue
        prefix = "/".join(p.strip("/") for p in stack if p)
        if (m := _EX_ROUTE.match(stripped)) is not None:
            yield number, m["verb"].upper(), _join(prefix, m["path"])
        elif (m := _EX_LIVE.match(stripped)) is not None:
            yield number, "GET", _join(prefix, m["path"])
        elif (m := _EX_RESOURCES.match(stripped)) is not None:
            only = _ex_atom_set(m["opts"], "only")
            except_ = _ex_atom_set(m["opts"], "except")
            for action, verbs, suffix in _EX_RESOURCE_ACTIONS:
                if (only is not None and action not in only) or (
                    except_ is not None and action in except_
                ):
                    continue
                for verb in verbs:
                    yield number, verb, _join(prefix, m["path"]) + suffix


def _ex_atom_set(opts: str, key: str) -> set[str] | None:
    for m in _EX_ATOM_LIST.finditer(opts):
        if m.group(1) == key:
            return set(re.findall(r":(\w+)", m.group(2)))
    return None


def phoenix_routes(view: FileView) -> Iterator[EntryPoint]:
    """Phoenix router DSL: ``get``/``post``, ``live`` and ``resources`` inside ``scope`` blocks."""
    if view.parse.language is not Language.ELIXIR:
        return
    if not re.search(r"^[ \t]*use\s+(?:[\w.]*Web,\s*:router|Phoenix\.Router)\b", view.text, re.M):
        return
    for line, verb, path in _ex_scoped_routes(view):
        yield _entry(view, "phoenix", EntryKind.HTTP, "phoenix", line, f"{verb} {path}")


_PLUG_ROUTE = re.compile(
    r"""^[ \t]*(?P<verb>get|post|put|patch|delete)\s+\(?\s*"(?P<path>[^"]*)"\)?\s+do\b""",
    re.MULTILINE,
)


def plug_routes(view: FileView) -> Iterator[EntryPoint]:
    """``Plug.Router`` blocks: ``get "/orders/:id" do ... end``."""
    if view.parse.language is not Language.ELIXIR or "use Plug.Router" not in view.text:
        return
    for m, line in view.finditer(_PLUG_ROUTE):
        yield _entry(
            view,
            "plug",
            EntryKind.HTTP,
            "plug",
            line,
            f"{m['verb'].upper()} {_join('', m['path'])}",
        )


_LUA_SHEBANG = re.compile(r"\A#![^\n]*\b(?:lua|luajit|texlua)[\w.]*\b")
_LUA_MAIN_GUARD = re.compile(
    r"^if\s+not\s+pcall\(\s*debug\.getlocal\s*,\s*4\s*,\s*1\s*\)", re.MULTILINE
)
_LOVE_CALLBACK = re.compile(r"^function\s+love\.(?P<name>load|update|draw)\s*\(", re.MULTILINE)


def lua_main(view: FileView) -> Iterator[EntryPoint]:
    """A script run by the interpreter: a ``lua`` shebang or the "is this the main chunk" guard."""
    if view.parse.language is not Language.LUA:
        return
    if _LUA_SHEBANG.match(view.text):
        yield _entry(view, "lua_main", EntryKind.PROGRAM, "lua", 1, "lua script")
        return
    for _, line in view.finditer(_LUA_MAIN_GUARD):
        yield _entry(view, "lua_main", EntryKind.PROGRAM, "lua", line, "main chunk guard")


def love2d_main(view: FileView) -> Iterator[EntryPoint]:
    """``main.lua`` of a LOVE game: its ``love.load`` is where the game starts."""
    if view.parse.language is not Language.LUA or posixpath.basename(view.path) != "main.lua":
        return
    callbacks = list(view.finditer(_LOVE_CALLBACK))
    for match, line in callbacks:
        if match["name"] == "load":
            yield _entry(
                view, "love2d", EntryKind.PROGRAM, "love2d", line, "love.load", "love.load"
            )
            return
    if callbacks:
        match, line = callbacks[0]
        label = f"love.{match['name']}"
        yield _entry(view, "love2d", EntryKind.PROGRAM, "love2d", line, label, label)


_LAPIS_ROUTE = re.compile(
    r"""^[ \t]*\w+\s*:\s*(?P<verb>get|post|put|delete|patch)\s*\(?\s*"""
    r"""(?:"[^"]*"\s*,\s*)?["'](?P<path>/[^"']*)["']""",
    re.MULTILINE,
)
_LAPIS_MATCH = re.compile(
    r"""^[ \t]*\w+\s*:\s*match\s*\(?\s*(?:["'][^"']*["']\s*,\s*)?["'](?P<path>/[^"']*)["']""",
    re.MULTILINE,
)


def lapis_routes(view: FileView) -> Iterator[EntryPoint]:
    """Lapis: ``app:get("/path", ...)`` and ``app:match("name", "/path", ...)``."""
    if view.parse.language is not Language.LUA or not view.imports("lapis"):
        return
    for m, line in view.finditer(_LAPIS_ROUTE):
        verb = m["verb"].upper()
        yield _entry(view, "lapis", EntryKind.HTTP, "lapis", line, f"{verb} {_join('', m['path'])}")
    for m, line in view.finditer(_LAPIS_MATCH):
        yield _entry(view, "lapis", EntryKind.HTTP, "lapis", line, f"ANY {_join('', m['path'])}")


_FLUTTER_RUN_APP = re.compile(r"\brunApp\s*\(")
_SHELF_ROUTE = re.compile(
    r"""\b\w+\s*\.\s*(?P<verb>get|post|put|delete|patch|all)\s*\(\s*(?P<q>['"])(?P<path>/[^'"]*)(?P=q)"""
)
_SHELF_ANNOTATION = re.compile(
    r"""@Route\s*\.\s*(?P<verb>get|post|put|delete|patch|all)\s*\(\s*(?P<q>['"])(?P<path>/[^'"]*)(?P=q)"""
)
_DART_FROG_ROUTE = re.compile(r"^routes/(?P<route>.*)\.dart$")


def dart_main(view: FileView) -> Iterator[EntryPoint]:
    """A top-level ``main`` of an executable (``bin/``, ``tool/``) or a Flutter app."""
    if view.parse.language is not Language.DART:
        return
    for sym in _top_level(view, "main"):
        runs_app = bool(_FLUTTER_RUN_APP.search(view.text))
        if runs_app:
            yield _entry(
                view,
                "flutter",
                EntryKind.UI,
                "flutter",
                sym.start_line,
                "runApp",
                sym.qualified_name,
            )
        elif (
            view.path.startswith(("bin/", "tool/"))
            or "/bin/" in view.path
            or view.path == "lib/main.dart"
        ):
            yield _entry(
                view,
                "dart_main",
                EntryKind.PROGRAM,
                "dart",
                sym.start_line,
                "void main",
                sym.qualified_name,
            )


def _shelf_path(path: str) -> str:
    """``/orders/<id>`` (shelf_router) as ``/orders/:id``."""
    return _join("", re.sub(r"<(\w+)(?:\|[^>]*)?>", r":\1", path))


def shelf_routes(view: FileView) -> Iterator[EntryPoint]:
    """``shelf_router``: ``router.get(path, handler)`` and ``@Route.get(path)`` handlers."""
    if view.parse.language is not Language.DART or not view.imports("package:shelf_router"):
        return
    for m, line in view.finditer(_SHELF_ROUTE):
        verb = "ANY" if m["verb"] == "all" else m["verb"].upper()
        yield _entry(
            view, "shelf", EntryKind.HTTP, "shelf", line, f"{verb} {_shelf_path(m['path'])}"
        )
    for m, line in view.finditer(_SHELF_ANNOTATION):
        verb = "ANY" if m["verb"] == "all" else m["verb"].upper()
        yield _entry(
            view, "shelf", EntryKind.HTTP, "shelf", line, f"{verb} {_shelf_path(m['path'])}"
        )


def dart_frog_routes(view: FileView) -> Iterator[EntryPoint]:
    """Dart Frog: every file below ``routes/`` with an ``onRequest`` handler is a route."""
    if view.parse.language is not Language.DART:
        return
    match = _DART_FROG_ROUTE.match(view.path)
    if match is None or not view.imports("package:dart_frog"):
        return
    for sym in _top_level(view, "onRequest"):
        route = re.sub(r"\[(\w+)\]", r":\1", match["route"])
        route = re.sub(r"(?:^|/)index$", "", route)
        yield _entry(
            view,
            "dart_frog",
            EntryKind.HTTP,
            "dart_frog",
            sym.start_line,
            f"ANY {_join('', route)}",
            sym.qualified_name,
        )


_HTTPZ_ROUTE = re.compile(
    r"""\b\w+\s*\.\s*(?P<verb>get|post|put|delete|patch|all)\s*\(\s*"(?P<path>/[^"]*)\""""
)


def zig_main(view: FileView) -> Iterator[EntryPoint]:
    """A public top-level ``main`` is where an executable starts."""
    if view.parse.language is not Language.ZIG:
        return
    for sym in _top_level(view, "main"):
        if sym.exported:
            yield _entry(
                view, "zig_main", EntryKind.PROGRAM, "zig", sym.start_line, "fn main", "main"
            )


def httpz_routes(view: FileView) -> Iterator[EntryPoint]:
    """http.zig: ``router.get("/orders/:id", handler, .{})``."""
    if view.parse.language is not Language.ZIG or not view.imports("httpz"):
        return
    for m, line in view.finditer(_HTTPZ_ROUTE):
        verb = "ANY" if m["verb"] == "all" else m["verb"].upper()
        yield _entry(view, "httpz", EntryKind.HTTP, "httpz", line, f"{verb} {_join('', m['path'])}")


_SCOTTY_ROUTE = re.compile(
    r"""^[ \t]*(?:\w+\s*<-\s*)?(?P<verb>get|post|put|delete|patch)\s+"(?P<path>/[^"]*)\"""",
    re.MULTILINE,
)


def haskell_main(view: FileView) -> Iterator[EntryPoint]:
    """A top-level ``main`` that the module exports is where an executable starts."""
    if view.parse.language is not Language.HASKELL:
        return
    for sym in _top_level(view, "main"):
        if sym.exported:
            yield _entry(
                view, "haskell_main", EntryKind.PROGRAM, "haskell", sym.start_line, "main", "main"
            )


def scotty_routes(view: FileView) -> Iterator[EntryPoint]:
    """Scotty: ``get "/orders/:id" showOrder`` inside the ``ScottyM`` monad."""
    if view.parse.language is not Language.HASKELL or not view.imports("Web.Scotty"):
        return
    for m, line in view.finditer(_SCOTTY_ROUTE):
        yield _entry(
            view, "scotty", EntryKind.HTTP, "scotty", line, f"{m['verb'].upper()} {m['path']}"
        )


_JULIA_SCRIPT = re.compile(
    r"^[ \t]*(?:if\s+(?:abspath\(PROGRAM_FILE\)|PROGRAM_FILE)\s*==\s*@__FILE__\b|\(?@main\b)",
    re.MULTILINE,
)
_OXYGEN_ROUTE = re.compile(
    r"""^[ \t]*@(?P<verb>get|post|put|delete|patch)\b\s*\(?\s*"(?P<path>/[^"]*)\"""",
    re.MULTILINE,
)
_GENIE_ROUTE = re.compile(
    r"""\broute\s*\(\s*"(?P<path>/[^"]*)"(?P<rest>[^)\n]*)\)""",
)
_GENIE_METHOD = re.compile(r"\bmethod\s*=\s*(?:Genie\.Router\.)?(GET|POST|PUT|DELETE|PATCH)\b")


def _julia_uses(view: FileView, package: str) -> bool:
    return (
        re.search(rf"^[ \t]*(?:using|import)\s[^\n]*\b{package}\b", view.text, re.MULTILINE)
        is not None
    )


def julia_script(view: FileView) -> Iterator[EntryPoint]:
    """A script guarded by ``abspath(PROGRAM_FILE) == @__FILE__``, or a ``@main`` entry function."""
    if view.parse.language is not Language.JULIA:
        return
    for m, line in view.finditer(_JULIA_SCRIPT):
        label = "@main" if "@main" in m.group(0) else "PROGRAM_FILE guard"
        yield _entry(view, "julia_script", EntryKind.PROGRAM, "julia", line, label)


def oxygen_routes(view: FileView) -> Iterator[EntryPoint]:
    """Oxygen.jl: ``@get "/orders/{id}" function show(req, id) ... end``."""
    if view.parse.language is not Language.JULIA or not _julia_uses(view, "Oxygen"):
        return
    for m, line in view.finditer(_OXYGEN_ROUTE):
        yield _entry(
            view, "oxygen", EntryKind.HTTP, "oxygen", line, f"{m['verb'].upper()} {m['path']}"
        )


def genie_routes(view: FileView) -> Iterator[EntryPoint]:
    """Genie.jl: ``route("/orders/:id", method = POST) do ... end``; the default method is GET."""
    if view.parse.language is not Language.JULIA or not _julia_uses(view, "Genie"):
        return
    for m, line in view.finditer(_GENIE_ROUTE):
        verb = _GENIE_METHOD.search(m["rest"])
        yield _entry(
            view,
            "genie",
            EntryKind.HTTP,
            "genie",
            line,
            f"{verb.group(1) if verb else 'GET'} {m['path']}",
        )


_GIRAFFE_ROUTE = re.compile(
    r"""\b(?P<verb>GET|POST|PUT|DELETE|PATCH)\s*>=>\s*(?P<fn>routef?|routeCi|routex)\s+"(?P<path>[^"]*)\"""",
)
_FALCO_ROUTE = re.compile(
    r"""^[ \t\[;]*(?P<verb>get|post|put|delete|patch)(?P<typed>f?)\s+"(?P<path>[^"]*)"\s+""",
    re.MULTILINE,
)
_FS_FORMATS = {
    "i": "int",
    "d": "int64",
    "u": "uint64",
    "s": "string",
    "O": "guid",
    "b": "bool",
    "c": "char",
    "f": "float",
}


def _giraffe_path(path: str) -> str:
    """``/orders/%i`` is ``/orders/{int}``: ``routef`` format specifiers are typed holes."""
    return _join("", re.sub(r"%([idusObcf])", lambda m: "{" + _FS_FORMATS[m[1]] + "}", path))


def fsharp_main(view: FileView) -> Iterator[EntryPoint]:
    """The function marked ``[<EntryPoint>]``, the last declaration of a project."""
    if view.parse.language is not Language.FSHARP:
        return
    for sym in view.parse.symbols:
        if "EntryPoint" in sym.decorators and sym.kind is SymbolKind.FUNCTION:
            yield _entry(
                view,
                "fsharp_main",
                EntryKind.PROGRAM,
                "fsharp",
                sym.start_line,
                "[<EntryPoint>]",
                sym.qualified_name,
            )


def giraffe_routes(view: FileView) -> Iterator[EntryPoint]:
    """Giraffe ``GET >=> route "/orders" >=> handler`` and ``routef "/orders/%i"`` handlers."""
    if view.parse.language is not Language.FSHARP or not view.imports("Giraffe"):
        return
    for m, line in view.finditer(_GIRAFFE_ROUTE):
        path = _giraffe_path(m["path"]) if m["fn"] == "routef" else _join("", m["path"])
        yield _entry(view, "giraffe", EntryKind.HTTP, "giraffe", line, f"{m['verb']} {path}")


def falco_routes(view: FileView) -> Iterator[EntryPoint]:
    """Falco and Saturn ``get "/orders" handler`` entries of an endpoint or ``router`` list."""
    if view.parse.language is not Language.FSHARP:
        return
    framework = "saturn" if view.imports("Saturn") else "falco" if view.imports("Falco") else None
    if framework is None:
        return
    for m, line in view.finditer(_FALCO_ROUTE):
        path = _giraffe_path(m["path"]) if m["typed"] else _join("", m["path"])
        yield _entry(
            view,
            framework,
            EntryKind.HTTP,
            framework,
            line,
            f"{m['verb'].upper()} {path}",
        )


_OCAML_MAIN = re.compile(r"^let\s+(?:\(\)|_)\s*(?::\s*unit\s*)?=", re.MULTILINE)
_DREAM_ROUTE = re.compile(
    r"""\bDream\.(?P<verb>get|post|put|delete|patch|head|options)\s+"(?P<path>/[^"]*)\"""",
)
_OPIUM_ROUTE = re.compile(
    r"""\b(?:Opium\.)?App\.(?P<verb>get|post|put|delete|patch|head|options)\s+"(?P<path>/[^"]*)\"""",
)


def ocaml_main(view: FileView) -> Iterator[EntryPoint]:
    """A toplevel ``let () = ...`` runs when an executable starts; a library has none.

    Only the first one of a file counts (a program file often has a few, one per step)."""
    if view.parse.language is not Language.OCAML:
        return
    for _m, line in view.finditer(_OCAML_MAIN):
        yield _entry(view, "ocaml_main", EntryKind.PROGRAM, "ocaml", line, "let () =")
        return


def dream_routes(view: FileView) -> Iterator[EntryPoint]:
    """Dream: ``Dream.get "/orders/:id" show_order`` in a router list."""
    if view.parse.language is not Language.OCAML:
        return
    for m, line in view.finditer(_DREAM_ROUTE):
        yield _entry(
            view, "dream", EntryKind.HTTP, "dream", line, f"{m['verb'].upper()} {m['path']}"
        )


def opium_routes(view: FileView) -> Iterator[EntryPoint]:
    """Opium: ``App.get "/orders/:id" show_order``."""
    if view.parse.language is not Language.OCAML or "Opium" not in view.text:
        return
    for m, line in view.finditer(_OPIUM_ROUTE):
        yield _entry(
            view, "opium", EntryKind.HTTP, "opium", line, f"{m['verb'].upper()} {m['path']}"
        )


_SHELL_SHEBANG = re.compile(r"\A#![^\n]*\b(?:ba|da|k|z|a)?sh\b")
_SHELL_SOURCED_GUARD = re.compile(
    r"""^[ \t]*(?:if\s+)?\[\[?\s*"?\$\{BASH_SOURCE(?:\[0\]|\[@\])?\}"?\s*(?:==|=)\s*"?\$\{?0\}?"?"""
    r"""\s*\]\]?""",
    re.MULTILINE,
)
_PERL_SHEBANG = re.compile(r"\A#![^\n]*\bperl[\d.]*\b")
_PERL_MAIN_GUARD = re.compile(
    r"""^[ \t]*(?:(?:__PACKAGE__\s*->\s*\w+|&?main|exit\s+main|exit\s+__PACKAGE__\s*->\s*\w+)"""
    r"""\s*(?:\([^;\n]*\))?\s*(?:unless\s+caller|if\s+!\s*caller|unless\s+caller\s*\(\s*\))"""
    r"""|caller\s+or\s+(?:exit\s+)?(?:__PACKAGE__\s*->\s*\w+|&?main)\b)""",
    re.MULTILINE,
)
_PERL_ROUTE = re.compile(
    r"""^[ \t]*(?P<verb>get|post|put|del|delete|patch|options|any|websocket)\s*\(?\s*"""
    r"""(?:\[[^\]]*\]\s*=>\s*)?(?P<q>['"])(?P<path>/[^'"]*)(?P=q)""",
    re.MULTILINE,
)
_MOJO_CONTROLLER_ROUTE = re.compile(
    r"""\b\w+\s*->\s*(?P<verb>get|post|put|delete|patch|options|any|websocket)\s*\(\s*"""
    r"""(?:\[[^\]]*\]\s*=>\s*)?(?P<q>['"])(?P<path>/[^'"]*)(?P=q)"""
)
_PLACKUP_APP = re.compile(
    r"->\s*to_app\b|^\s*builder\s*\{|^\s*sub\s*\{|^\s*\$app\s*;?\s*$", re.MULTILINE
)


def _perl_verb(verb: str) -> str:
    return {"del": "DELETE", "any": "ANY"}.get(verb, verb.upper())


def _mojo_path(path: str) -> str:
    """``/orders/<id>`` and ``/files/<*rest>`` (Mojolicious) as ``/orders/:id``."""
    return _join("", re.sub(r"<[#*]?(\w+)(?::[^>]*)?>", r":\1", path))


def shell_main(view: FileView) -> Iterator[EntryPoint]:
    """A shell script run directly: an `sh` or `bash` shebang or the `BASH_SOURCE == $0` guard."""
    if view.parse.language is not Language.BASH:
        return
    if _SHELL_SHEBANG.match(view.text):
        yield _entry(view, "shell_main", EntryKind.PROGRAM, "shell", 1, "shell script")
        return
    for _, line in view.finditer(_SHELL_SOURCED_GUARD):
        yield _entry(view, "shell_main", EntryKind.PROGRAM, "shell", line, "run directly guard")
        return


def perl_main(view: FileView) -> Iterator[EntryPoint]:
    """A script run by the interpreter: a ``perl`` shebang or the ``unless caller`` guard."""
    if view.parse.language is not Language.PERL or view.path.endswith(".psgi"):
        return
    if _PERL_SHEBANG.match(view.text):
        yield _entry(view, "perl_main", EntryKind.PROGRAM, "perl", 1, "perl script")
        return
    for _, line in view.finditer(_PERL_MAIN_GUARD):
        yield _entry(view, "perl_main", EntryKind.PROGRAM, "perl", line, "unless caller")
        return


def mojolicious_lite_routes(view: FileView) -> Iterator[EntryPoint]:
    """Mojolicious::Lite: ``get '/orders/:id' => sub { ... };`` at the top of a script."""
    if view.parse.language is not Language.PERL or not view.imports("Mojolicious::Lite"):
        return
    for m, line in view.finditer(_PERL_ROUTE):
        label = f"{_perl_verb(m['verb'])} {_mojo_path(m['path'])}"
        yield _entry(view, "mojolicious_lite", EntryKind.HTTP, "mojolicious", line, label)


def mojolicious_routes(view: FileView) -> Iterator[EntryPoint]:
    """A Mojolicious application: ``$r->get('/orders/:id')->to('orders#show')`` in ``startup``."""
    if (
        view.parse.language is not Language.PERL
        or view.imports("Mojolicious::Lite")
        or not (
            view.imports("Mojolicious") or re.search(r"Mojo::Base\s+['\"]Mojolicious", view.text)
        )
    ):
        return
    for m, line in view.finditer(_MOJO_CONTROLLER_ROUTE):
        label = f"{_perl_verb(m['verb'])} {_mojo_path(m['path'])}"
        yield _entry(view, "mojolicious", EntryKind.HTTP, "mojolicious", line, label)


def dancer2_routes(view: FileView) -> Iterator[EntryPoint]:
    """Dancer2 (and Dancer): ``get '/orders/:id' => sub { ... };`` in a package that uses it."""
    if view.parse.language is not Language.PERL or not view.imports("Dancer2", "Dancer"):
        return
    for m, line in view.finditer(_PERL_ROUTE):
        verb = _perl_verb(m["verb"])
        yield _entry(
            view, "dancer2", EntryKind.HTTP, "dancer2", line, f"{verb} {_join('', m['path'])}"
        )


def plack_app(view: FileView) -> Iterator[EntryPoint]:
    """``app.psgi``: the PSGI application that ``plackup`` serves."""
    if view.parse.language is not Language.PERL or not view.path.endswith(".psgi"):
        return
    found = _PLACKUP_APP.search(view.text)
    line = view.line_at(found.start()) if found else 1
    yield _entry(
        view, "plack", EntryKind.HTTP, "plack", line, f"plackup {posixpath.basename(view.path)}"
    )


def csharp_main(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.CSHARP:
        return
    for sym in view.parse.symbols:
        if (
            sym.kind is SymbolKind.METHOD
            and sym.name == "Main"
            and "static" in sym.signature.split("Main(")[0].split()
        ):
            yield _entry(
                view,
                "csharp_main",
                EntryKind.PROGRAM,
                "dotnet",
                sym.start_line,
                "static Main",
                sym.qualified_name,
            )


_ASPNET_VERBS = {
    "HttpGet": "GET",
    "HttpPost": "POST",
    "HttpPut": "PUT",
    "HttpDelete": "DELETE",
    "HttpPatch": "PATCH",
}
_ASPNET_MINIMAL = re.compile(r"\b\w+\s*\.\s*Map(Get|Post|Put|Delete|Patch)\s*\(\s*\"([^\"]*)\"")


def aspnet_controllers(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.CSHARP or not view.imports("Microsoft.AspNetCore"):
        return
    for cls in view.parse.symbols:
        if cls.kind is not SymbolKind.CLASS:
            continue
        names = {m["name"]: m["args"] or "" for d in cls.decorators if (m := _DECO.match(d))}
        if "ApiController" not in names and not re.search(
            r":\s*(?:\w+,\s*)*Controller(?:Base)?\b", cls.signature
        ):
            continue
        base = (_first_string(names.get("Route", "")) or "").replace(
            "[controller]", cls.name.removesuffix("Controller").lower()
        )
        found = False
        for sym in view.parse.symbols:
            if sym.kind is not SymbolKind.METHOD or sym.parent != cls.qualified_name:
                continue
            for d in sym.decorators:
                m = _DECO.match(d)
                if m and m["name"] in _ASPNET_VERBS:
                    found = True
                    path = _join(base, _first_string(m["args"] or "") or "")
                    yield _entry(
                        view,
                        "aspnet",
                        EntryKind.HTTP,
                        "aspnet",
                        sym.start_line,
                        f"{_ASPNET_VERBS[m['name']]} {path}",
                        sym.qualified_name,
                    )
        if not found and "ApiController" in names:
            yield _entry(
                view,
                "aspnet",
                EntryKind.HTTP,
                "aspnet",
                cls.start_line,
                f"controller {base or '/'}",
                cls.qualified_name,
            )


def aspnet_minimal(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.CSHARP or not view.imports("Microsoft.AspNetCore"):
        return
    for match, line in view.finditer(_ASPNET_MINIMAL):
        yield _entry(
            view,
            "aspnet_minimal",
            EntryKind.HTTP,
            "aspnet",
            line,
            f"{match.group(1).upper()} {_join('', match.group(2))}",
        )


_BUILD_DIRS = ("dist/", "build/", "lib/", "out/")
_JS_EXTS = (".ts", ".tsx", ".mts", ".js", ".mjs", ".cjs", ".jsx")


def package_bin_sources(
    manifest_path: str, text: str, paths: frozenset[str]
) -> list[tuple[str, str]]:
    """Map the ``bin`` entries of a package.json to the source files that produce them."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, dict):
        return []
    bin_field = data.get("bin")
    bins: dict[str, str] = {}
    if isinstance(bin_field, str):
        bins[str(data.get("name", "bin"))] = bin_field
    elif isinstance(bin_field, dict):
        bins = {str(k): v for k, v in bin_field.items() if isinstance(v, str)}
    base = posixpath.dirname(manifest_path)
    found: list[tuple[str, str]] = []
    for name, target in sorted(bins.items()):
        rel = posixpath.normpath(target)
        stem = posixpath.splitext(rel)[0]
        candidates = [stem]
        for build in _BUILD_DIRS:
            if rel.startswith(build):
                candidates += [posixpath.join("src", stem[len(build) :]), stem[len(build) :]]
        for candidate in candidates:
            hit = next(
                (
                    p
                    for ext in _JS_EXTS
                    if (p := posixpath.normpath(posixpath.join(base, candidate + ext))) in paths
                ),
                None,
            )
            if hit:
                found.append((name, hit))
                break
    return found


def package_bin(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language not in JS_LANGS:
        return
    for manifest, text in view.facts.manifests.items():
        for name, source in package_bin_sources(manifest, text, view.facts.paths):
            if source == view.path:
                yield _entry(view, "package_bin", EntryKind.PROGRAM, "node", 1, f"bin {name}")


# ---------------------------------------------------------------------- CLIs


def _cli(
    detector: str,
    framework: str,
    language: Language | frozenset[Language],
    imports: tuple[str, ...],
    pattern: str,
    label: str,
) -> Detector:
    langs = frozenset({language}) if isinstance(language, Language) else language
    regex = re.compile(pattern, re.M)

    def run(view: FileView) -> Iterator[EntryPoint]:
        if view.parse.language not in langs or not view.imports(*imports):
            return
        for _, line in view.finditer(regex):
            yield _entry(view, detector, EntryKind.CLI, framework, line, label)
            return  # one entry per file is enough: the first sign of the CLI

    return Detector(detector, run)


# ----------------------------------------------------------------------- HTTP

_METHODS = r"get|post|put|delete|patch|head|options"
_DECORATED_ROUTE = re.compile(rf"^\w+(?:\.\w+)*\.(?P<verb>{_METHODS}|route)\((?P<args>.*)\)$", re.S)


def _python_routes(framework: str, root: str) -> Detector:
    def run(view: FileView) -> Iterator[EntryPoint]:
        if view.parse.language is not Language.PYTHON or not view.imports(root):
            return
        for sym in view.parse.symbols:
            for deco in sym.decorators:
                m = _DECORATED_ROUTE.match(deco)
                if not m or (framework == "fastapi" and m["verb"] == "route"):
                    continue
                path = _first_string(m["args"]) or "/"
                verb = m["verb"].upper() if m["verb"] != "route" else "ROUTE"
                yield _entry(
                    view,
                    framework,
                    EntryKind.HTTP,
                    framework,
                    sym.start_line,
                    f"{verb} {path}",
                    sym.qualified_name,
                )

    return Detector(framework, run)


def django_urls(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.PYTHON or posixpath.basename(view.path) != "urls.py":
        return
    if not view.imports("django"):
        return
    for _match, line in view.finditer(re.compile(r"^urlpatterns\b", re.M)):
        yield _entry(view, "django", EntryKind.HTTP, "django", line, "urlpatterns")
        break


def _js_routes(framework: str, module: str) -> Detector:
    regex = re.compile(rf"""\b\w+\s*\.\s*(?P<verb>{_METHODS})\(\s*["'`](?P<path>/[^"'`]*)["'`]""")

    def run(view: FileView) -> Iterator[EntryPoint]:
        if view.parse.language not in JS_LANGS or not view.imports(module):
            return
        for m, line in view.finditer(regex):
            yield _entry(
                view, framework, EntryKind.HTTP, framework, line, f"{m['verb'].upper()} {m['path']}"
            )

    return Detector(framework, run)


_NEXT_ROUTE = re.compile(r"^(?:src/)?app/(?P<dir>(?:.+/)?)route\.(?:ts|js|mjs)$")
_NEXT_API = re.compile(r"^(?:src/)?pages/api/(?P<rest>.+)\.(?:ts|js|mjs)$")
_NEXT_PAGE = re.compile(r"^(?:src/)?app/(?P<dir>(?:.+/)?)page\.(?:tsx|jsx|ts|js)$")
_NEXT_PAGES = re.compile(r"^(?:src/)?pages/(?P<rest>(?!api/).+)\.(?:tsx|jsx)$")


def _next_path(parts: str) -> str:
    segments = [s for s in parts.split("/") if s and not (s.startswith("(") and s.endswith(")"))]
    if segments and segments[-1] == "index":
        segments.pop()
    return "/" + "/".join(segments)


def nextjs_routes(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language not in JS_LANGS or "next" not in view.facts.js_dependencies:
        return
    if m := _NEXT_ROUTE.match(view.path):
        yield _entry(
            view, "nextjs_routes", EntryKind.HTTP, "nextjs", 1, f"route {_next_path(m['dir'])}"
        )
    elif m := _NEXT_API.match(view.path):
        yield _entry(
            view,
            "nextjs_routes",
            EntryKind.HTTP,
            "nextjs",
            1,
            f"route {_next_path('api/' + m['rest'])}",
        )
    elif m := _NEXT_PAGE.match(view.path):
        yield _entry(
            view, "nextjs_pages", EntryKind.UI, "nextjs", 1, f"page {_next_path(m['dir'])}"
        )
    elif (m := _NEXT_PAGES.match(view.path)) and not m["rest"].startswith("_"):
        yield _entry(
            view, "nextjs_pages", EntryKind.UI, "nextjs", 1, f"page {_next_path(m['rest'])}"
        )


_SPRING_VERBS = {
    "GetMapping": "GET",
    "PostMapping": "POST",
    "PutMapping": "PUT",
    "DeleteMapping": "DELETE",
    "PatchMapping": "PATCH",
    "RequestMapping": "ANY",
}
_DECO = re.compile(r"^(?P<name>\w+)(?:\((?P<args>.*)\))?$", re.S)


def spring_controllers(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language not in JVM_LANGS or not view.imports("org.springframework"):
        return
    for cls in view.parse.symbols:
        names = {m["name"]: m["args"] or "" for d in cls.decorators if (m := _DECO.match(d))}
        if cls.kind is not SymbolKind.CLASS or not (
            {"RestController", "Controller"} & names.keys()
        ):
            continue
        base = _first_string(names.get("RequestMapping", "")) or ""
        found = False
        for sym in view.parse.symbols:
            if sym.kind is not SymbolKind.METHOD or sym.parent != cls.qualified_name:
                continue
            for d in sym.decorators:
                m = _DECO.match(d)
                if m and m["name"] in _SPRING_VERBS:
                    verb = _SPRING_VERBS[m["name"]]
                    path = _join(base, _first_string(m["args"] or "") or "")
                    found = True
                    yield _entry(
                        view,
                        "spring",
                        EntryKind.HTTP,
                        "spring",
                        sym.start_line,
                        f"{verb} {path}",
                        sym.qualified_name,
                    )
        if not found:
            yield _entry(
                view,
                "spring",
                EntryKind.HTTP,
                "spring",
                cls.start_line,
                f"controller {base or '/'}",
                cls.qualified_name,
            )


_GO_PATH = r"""\(\s*"(?P<path>[^"]+)\""""
_GO_HTTP = r"\.(?:HandleFunc|Handle)" + _GO_PATH
_GO_GIN = r"\.(?P<verb>GET|POST|PUT|DELETE|PATCH)" + _GO_PATH
_GO_CHI = r"\.(?P<verb>Get|Post|Put|Delete|Patch)" + _GO_PATH


def _go_routes(detector: str, framework: str, module: str, pattern: str) -> Detector:
    regex = re.compile(pattern)

    def run(view: FileView) -> Iterator[EntryPoint]:
        if view.parse.language is not Language.GO or not view.imports(module):
            return
        for m, line in view.finditer(regex):
            verb = m.groupdict().get("verb")
            label = f"{verb.upper()} {m['path']}" if verb else f"ANY {m['path']}"
            yield _entry(view, detector, EntryKind.HTTP, framework, line, label)

    return Detector(detector, run)


_AXUM_ROUTE = re.compile(rf"""\.route\(\s*"(?P<path>[^"]+)"\s*,\s*(?P<verb>{_METHODS})\(""")
_ACTIX_ATTR = re.compile(rf"""#\[(?P<verb>{_METHODS})\(\s*"(?P<path>[^"]+)\"""")


def axum_routes(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.RUST or not view.imports("axum"):
        return
    for m, line in view.finditer(_AXUM_ROUTE):
        yield _entry(view, "axum", EntryKind.HTTP, "axum", line, f"{m['verb'].upper()} {m['path']}")


def actix_routes(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.RUST or not view.imports("actix_web"):
        return
    for m, line in view.finditer(_ACTIX_ATTR):
        yield _entry(
            view, "actix", EntryKind.HTTP, "actix", line, f"{m['verb'].upper()} {m['path']}"
        )


# ------------------------------------------------------------------- UI and jobs

_REACT_ROOT = re.compile(r"\b(?:createRoot|hydrateRoot)\(|\bReactDOM\.render\(")


def react_root(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language not in JS_LANGS or not view.imports("react-dom"):
        return
    for _, line in view.finditer(_REACT_ROOT):
        yield _entry(view, "react_root", EntryKind.UI, "react", line, "React root")
        return


def celery_tasks(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language is not Language.PYTHON or not view.imports("celery"):
        return
    for sym in view.parse.symbols:
        if any(re.match(r"^(?:\w+\.task|shared_task)\b", d) for d in sym.decorators):
            yield _entry(
                view,
                "celery",
                EntryKind.JOB,
                "celery",
                sym.start_line,
                f"task {sym.name}",
                sym.qualified_name,
            )


_CRON_JS = re.compile(r"\bcron\.schedule\(")


def node_cron(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language not in JS_LANGS or not view.imports("node-cron"):
        return
    for _, line in view.finditer(_CRON_JS):
        yield _entry(view, "node_cron", EntryKind.JOB, "node-cron", line, "cron schedule")


def spring_scheduled(view: FileView) -> Iterator[EntryPoint]:
    if view.parse.language not in JVM_LANGS or not view.imports("org.springframework"):
        return
    for sym in view.parse.symbols:
        if sym.kind is SymbolKind.METHOD and any(
            d.split("(")[0] == "Scheduled" for d in sym.decorators
        ):
            yield _entry(
                view,
                "spring_scheduled",
                EntryKind.JOB,
                "spring",
                sym.start_line,
                f"scheduled {sym.name}",
                sym.qualified_name,
            )


DETECTORS: tuple[Detector, ...] = (
    Detector("python_main", python_main),
    Detector("go_main", go_main),
    Detector("rust_main", rust_main),
    Detector("java_main", java_main),
    Detector("package_bin", package_bin),
    _cli("typer", "typer", Language.PYTHON, ("typer",), r"\bTyper\(|\btyper\.run\(", "Typer app"),
    _cli(
        "click",
        "click",
        Language.PYTHON,
        ("click",),
        r"^@\w+(?:\.\w+)*\.(?:command|group)\b",
        "click command",
    ),
    _cli(
        "argparse",
        "argparse",
        Language.PYTHON,
        ("argparse",),
        r"\bArgumentParser\(",
        "argparse parser",
    ),
    _cli(
        "commander",
        "commander",
        JS_LANGS,
        ("commander",),
        r"\bnew\s+Command\(|\bprogram\s*\.\s*command\(",
        "commander program",
    ),
    _cli("yargs", "yargs", JS_LANGS, ("yargs",), r"\byargs\(|\bhideBin\(", "yargs CLI"),
    _cli(
        "cobra",
        "cobra",
        Language.GO,
        ("github.com/spf13/cobra",),
        r"\bcobra\.Command\{",
        "cobra command",
    ),
    _cli(
        "picocli",
        "picocli",
        Language.JAVA,
        ("picocli",),
        r"^\s*@Command\b|\bnew\s+CommandLine\(",
        "picocli command",
    ),
    _python_routes("fastapi", "fastapi"),
    _python_routes("flask", "flask"),
    Detector("django", django_urls),
    _js_routes("express", "express"),
    _js_routes("fastify", "fastify"),
    Detector("nextjs", nextjs_routes),
    Detector("spring", spring_controllers),
    Detector("ruby_main", ruby_main),
    Detector("rails", rails_routes),
    Detector("sinatra", sinatra_routes),
    Detector("php_index", php_index),
    Detector("laravel", laravel_routes),
    Detector("symfony", symfony_routes),
    Detector("kotlin_main", kotlin_main),
    Detector("ktor", ktor_routes),
    Detector("cpp_main", cpp_main),
    Detector("crow", crow_routes),
    Detector("httplib", httplib_routes),
    Detector("swift_main", swift_main),
    Detector("vapor", vapor_routes),
    Detector("scala_main", scala_main),
    Detector("http4s", http4s_routes),
    Detector("scalatra", scalatra_routes),
    Detector("elixir_main", elixir_main),
    Detector("phoenix", phoenix_routes),
    Detector("plug", plug_routes),
    Detector("lua_main", lua_main),
    Detector("love2d", love2d_main),
    Detector("lapis", lapis_routes),
    Detector("dart_main", dart_main),
    Detector("shelf", shelf_routes),
    Detector("dart_frog", dart_frog_routes),
    Detector("zig_main", zig_main),
    Detector("httpz", httpz_routes),
    Detector("haskell_main", haskell_main),
    Detector("scotty", scotty_routes),
    Detector("julia_script", julia_script),
    Detector("oxygen", oxygen_routes),
    Detector("genie", genie_routes),
    Detector("ocaml_main", ocaml_main),
    Detector("dream", dream_routes),
    Detector("opium", opium_routes),
    Detector("shell_main", shell_main),
    Detector("fsharp_main", fsharp_main),
    Detector("giraffe", giraffe_routes),
    Detector("falco", falco_routes),
    Detector("perl_main", perl_main),
    Detector("mojolicious_lite", mojolicious_lite_routes),
    Detector("mojolicious", mojolicious_routes),
    Detector("dancer2", dancer2_routes),
    Detector("plack", plack_app),
    Detector("csharp_main", csharp_main),
    Detector("aspnet", aspnet_controllers),
    Detector("aspnet_minimal", aspnet_minimal),
    _go_routes("net_http", "net/http", "net/http", _GO_HTTP),
    _go_routes("gin", "gin", "github.com/gin-gonic/gin", _GO_GIN),
    _go_routes("chi", "chi", "github.com/go-chi/chi", _GO_CHI),
    Detector("axum", axum_routes),
    Detector("actix", actix_routes),
    Detector("react_root", react_root),
    Detector("celery", celery_tasks),
    Detector("node_cron", node_cron),
    Detector("spring_scheduled", spring_scheduled),
)
