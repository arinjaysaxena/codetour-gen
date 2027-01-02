# codetour-gen

Point it at a repository and get a guided tour: "start here, this is where requests enter, this is the core model...", built from real static analysis rather than a model's guess.

![A tour of the FastAPI fixture service in the viewer](docs/images/tour.png)

`codetour build` writes a static site (chapter sidebar with a stop filter (press `/`), keyboard navigation (`u` and `Shift+U` jump to the next and previous unread stop, `m` marks a stop unread, `n` and `Shift+N` jump between stops you have noted) with a `?` shortcut help, highlighted code, dependency minimap) that you can host anywhere, and a `.tour` file that plays in VS Code with the CodeTour extension.

## Install

Requires Python 3.11 or newer.

```sh
pipx install codetour-gen
# or from a checkout
git clone https://github.com/arinjaysaxena/codetour-gen && cd codetour-gen && uv sync
```

## Quick start

```sh
codetour build path/to/repo -o tour     # analyse and write a static site
codetour serve tour                     # http://127.0.0.1:8000/
```

Narration comes from any OpenAI-compatible model (Ollama by default). Without a model, stops are narrated from graph facts using templates.

```sh
CODETOUR_MODEL=llama3.2 codetour build path/to/repo
```

## CLI reference

| Command | What it does |
|---|---|
| `codetour scan [path] [--json]` | List the supported source files the engine would analyse. |
| `codetour stats [path] [--json]` | Parse the repository and report symbol and reference counts. `--json` prints the totals per language, files with syntax errors, parse failures and cache hits. |
| `codetour entries [path] [--kind K] [--json]` | List the detected entry points (programs, CLIs, HTTP routes, UI roots, jobs) with file, line, label and framework. `--kind` is repeatable; `--json` prints the full records. |
| `codetour ranking [path] [--files] [--top N] [--json]` | List the most important symbols (or files) with the PageRank, fan-in, churn and docs components behind each score. |
| `codetour callers SYMBOL [path] [--min-confidence C] [--json]` | Show who calls a symbol and what it calls, with the line and confidence of each link. `SYMBOL` is an id (`path::Qualified.name`), a qualified name or a simple name; every match is listed. Exits 1 when nothing matches. |
| `codetour impact SYMBOL [path] [--depth N] [--min-confidence C] [--json]` | Show what a change to a symbol can reach: callers, instantiators and subclasses up to `N` hops away (default 3), with their distance, the files involved and the entry points among them. `SYMBOL` is resolved as for `callers`. Exits 1 when nothing matches. |
| `codetour route FROM TO [path] [--min-confidence C] [--json]` | Show the shortest chain of calls, instantiations and subclassing that leads from one symbol to another, with the line of each hop. Exits 1 when no chain exists or a symbol is unknown. |
| `codetour unused [path] [--methods] [--check] [--json]` | List functions and classes that nothing in the repository calls, instantiates or extends: candidates for dead code. Entry-point handlers, decorated symbols, dunder names, `main`, tests, generated and vendored files are left out; uses the analysis cannot see (reflection, dynamic dispatch, other repositories) are not counted. `--methods` adds methods. `--check` exits 1 when anything is listed. |
| `codetour orphans [path] [--check] [--json]` | List files that no other file imports, calls into, builds or extends, skipping entry-point files, package markers, tests, generated and vendored code: candidates for dead files. Loading by path or reflection is not seen. `--check` exits 1 when anything is listed. |
| `codetour outline FILE [path] [--json]` | List the symbols a file defines in source order with kind, line range, visibility and how many places use each. Exits 1 for a file with no analysed symbols. |
| `codetour imports FILE [path] [--min-confidence C] [--json]` | Show the files a file imports and the files that import it, with the line and confidence of each link. Exits 1 for a file the analysis did not see. |
| `codetour cycles [path] [--min-confidence C] [--check] [--json]` | List groups of files that import each other, directly or through other files, with one concrete import loop per group. `--check` exits 1 when a cycle is found. |
| `codetour build [path] -o DIR` | Write the static tour site (and `.tours/overview.tour` in the repository). |
| `codetour json [path] -o FILE` | Print or write the versioned `tour.json`. |
| `codetour export [path] -o DIR` | Write a CodeTour `.tour` file (default `<path>/.tours`). |
| `codetour markdown [path] -o FILE` | Write the tour as one Markdown document with code excerpts (stdout by default). |
| `codetour quality [path] [--top N] [--min-coverage F] [--min-entry-coverage F] [--min-balance F] [--min-file-coverage F] [--baseline file] [--tolerance F] [--summary file] [--junit file] [--github] [--sarif file] [--json]` | Score how well the overview tour covers the top-ranked code, entry points and chapters. `--summary <file>` appends the report as a Markdown table (with the `--min-coverage` verdict), e.g. to `$GITHUB_STEP_SUMMARY`; `--junit <file>` writes a JUnit XML report that fails when the gate does; `--github` prints each unmet gate as a GitHub Actions `::error` annotation. `--baseline <file>` (an earlier `--json` output) fails the run when a coverage metric or the balance fell by more than `--tolerance` (default 0.02). |
| `codetour verify [path\|file.tour] [--json] [--github] [--sarif file] [--junit file] [--summary file] [--fix]` | Check committed `.tour` files against the code; exit 1 on deleted files, out-of-range lines or moved symbols (for CI). `--github` prints each problem as a GitHub Actions error annotation on the `.tour` file. `--sarif <file>` writes the problems as a SARIF 2.1.0 log for GitHub code scanning (`github/codeql-action/upload-sarif`). `--junit <file>` writes a JUnit XML report with one test case per `.tour` file (failed when it has stale steps) for CI test-result views. `--summary <file>` appends a Markdown table of the problems to a file, e.g. `$GITHUB_STEP_SUMMARY` for the job summary page. Hand-written steps are checked as well: `directory` steps must still be directories and `pattern` steps (without a line) must still match a line of their file. `--fix` first moves steps whose symbol is now defined on exactly one other line of its file; ambiguous or deleted code is left for you. |
| `codetour serve [DIR] [--host H] [--port N]` | Serve a built site locally. |
| `codetour watch [path] -o DIR [--interval S] [--no-serve]` | Build, serve and rebuild whenever a source file changes (reload the page to see it). |

Common options: `-q/--question "..."` and `--base REV` (build/json/export/markdown), `--depth quick|standard|deep`, `--max-files N` (default 5000), `--exclude PATTERN` (repeatable, `.gitignore` syntax; a `.codetourignore` file at the repository root works the same), `--include PATTERN` (repeatable; keep only matching files, e.g. `--include services/api/` to tour one part of a monorepo), `--name TEXT` (build/watch/json/export/markdown; the repository name shown in the tour, instead of the directory name, which is often meaningless in CI checkouts), `--no-cache` (build/json), `--model`, `--base-url`, `--viewer DIR`.
Environment: `CODETOUR_MODEL`, `CODETOUR_BASE_URL` (default `http://localhost:11434/v1`), `CODETOUR_API_KEY`, `CODETOUR_VIEWER_DIST`.

Deploying to GitHub Pages: [docs/deploy-github-pages.md](docs/deploy-github-pages.md).

## Narration cache

With a model configured, each reply is cached under `.codetour/cache` (next to the parse cache) and reused when the stop's prompt is unchanged: same code, same callers and callees, same previous summary, same model and endpoint. Rebuilds and `codetour watch` therefore only ask the model about what changed. Replies are re-checked against the symbol table every time they are used, and `--no-cache` bypasses the cache.

## Tour a question

Instead of the general overview, tour only the code that answers a question:

```sh
codetour build . -q "how does checkout work?" -o tour
codetour json . --question "how are orders saved?"
```

The question is reduced to content words. Symbols whose name, owner, path or signature contain them are *matches*; their direct callers and callees come along as *related* code. The best candidates become stops, ordered callers first, with entry points leading. Each stop says which words it matched. If nothing matches, the command exits with code 1 and names the words it searched for, so rephrase using names from the code. The search is lexical over the dependency graph (no model needed); narration works as usual.

## Tour a change

Explain what a branch or pull request changes, in terms of the code around it:

```sh
codetour build . --base origin/main -o tour
codetour json . --base HEAD~3
```

`--base` compares the working tree with a git revision. The tour has two chapters: the functions and classes that changed (callers first, showing the changed lines), and the unchanged code that calls into them and may behave differently now. Tests and non-source files are left out. Exit code 1 means the diff touches no function or class; 2 means git failed (not a repository, unknown revision). `--base` and `--question` cannot be combined.

## How it works

1. **Scan and parse**: a gitignore-aware walk, then tree-sitter queries extract symbols and references (imports, calls, inheritance, instantiation), cached by content hash and parsed in parallel.
2. **Resolve**: imports are resolved per language (relative paths and `tsconfig` paths, Python packages, Java packages, Go modules, Rust `crate::` paths, C# namespaces, Kotlin packages, PHP PSR-4 autoloading, Ruby `require`/`require_relative`, Scala packages, Lua `require` through `package.path`, Dart `package:` and relative imports through `pubspec.yaml`, Zig `@import` of relative `.zig` files, Haskell module names as paths below the source directories, Julia `include` paths and `using`/`import` of modules by the file named after them, OCaml modules by the file named after them (`open` and qualified paths), Perl `use`/`require`/`use parent` through `use lib` and `lib/`, Elixir `alias`/`import`/`use` by the module-name path convention, Swift modules as SwiftPM targets, C/C++ `#include` through the include directories) into a dependency graph. Every edge carries a confidence level; ambiguous references are reported, never guessed.
3. **Find entry points**: program mains, CLIs, HTTP routes, UI roots and jobs.
4. **Rank**: PageRank, fan-in, recency-weighted git churn and README/doc mentions; tests, generated and vendored code are excluded.
5. **Plan**: 10-25 stops in four chapters (entry, flow, core domain, infrastructure) with trimmed code ranges.
6. **Narrate**: model text is validated, and every identifier must exist in the symbol table; offending sentences are dropped and fall back to templates.

Design details: [docs/DESIGN.md](docs/DESIGN.md).

## Supported languages and frameworks

Languages: TypeScript/JavaScript, Python, Java, Go, Rust, C#, Kotlin, PHP, Ruby, Swift, Scala, Elixir, Lua, Dart, Zig, Haskell, Julia, OCaml, Perl, Bash, F#, C and C++.

Entry detectors: `__main__`, `main` (Go, Rust, Java, Kotlin, C#), PHP `public/index.php`, Ruby `__FILE__` guards, Swift `@main` and `main.swift`, Scala `object ... extends App`/`IOApp`, `def main` and `@main`, Elixir `use Application` and `use Mix.Task`, Lua scripts (shebang or main-chunk guard) and LOVE `main.lua`, Dart `main` in `bin/` and `tool/` and Flutter `runApp`, Zig `pub fn main`, Julia `PROGRAM_FILE` guards and `@main`, OCaml `let () =`, Perl scripts (shebang or `unless caller`), shell scripts (shebang or a `BASH_SOURCE == $0` guard), Haskell exported `main`, C/C++ `int main`, package.json `bin`; CLIs: typer, click, argparse, commander, yargs, cobra, picocli; HTTP: FastAPI, Flask, Django URLs, Express, Fastify, Next.js routes, Spring controllers (Java and Kotlin), ASP.NET controllers and minimal APIs, Ktor, Laravel and Symfony routes, Rails routes (`get`/`post`, `resources`) and Sinatra routes, Vapor routes, http4s and Scalatra routes, Phoenix router and Plug.Router routes, Lapis routes, shelf_router routes and Dart Frog route files, http.zig routes, Oxygen.jl and Genie.jl routes, Dream and Opium routes, Mojolicious (Lite and applications), Dancer2 and PSGI `app.psgi` entry points, F# `[<EntryPoint>]`, Giraffe, Saturn and Falco routes, Scotty routes, Crow and cpp-httplib routes, net/http, gin, chi, axum, actix; UI: React roots; jobs: Celery, node cron, Spring `@Scheduled`.

## Reproducing the screenshot

```sh
codetour build tests/fixtures/repos/fastapi-service -o tour
codetour serve tour --port 8765
# open http://127.0.0.1:8765/ and press the right arrow once
```

## Known limitations

- Static analysis only: dynamic dispatch, reflection and metaprogramming produce missing or low-confidence edges.
- C and C++ are parsed with one grammar and no preprocessor: macros are not expanded, `#ifdef` branches are all read, and overloads, templates and ADL are not resolved, so a call to an overloaded name binds only when one definition is the closest. Other languages are not supported yet; see the roadmap in [PLAN.md](PLAN.md).
- Narration quality with a model depends on that model; the identifier check guards against invented names but not against vague prose.
- The 2,000-file parse-time target is checked by a test on the CI runner, not on arbitrary hardware.

## Development

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Release wheel (bundles the viewer): `pnpm install && pnpm build` in `viewer/`, then `uv build --wheel`.

Tests use the fixture repositories in `tests/fixtures/repos` (FastAPI, Express, Spring Boot, Go CLI, Rust axum, ASP.NET, Ktor, Laravel, Rails) and never need a network or an API key.

## License

MIT
