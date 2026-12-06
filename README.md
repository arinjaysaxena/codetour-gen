# codetour-gen

Point it at a repository and get a guided tour: "start here, this is where requests enter, this is the core model...", built from real static analysis rather than a model's guess.

> **Status: v1 rebuild in progress.** The analysis engine is a Python package on tree-sitter. Parsing, import resolution and the cross-file call graph work today; entry-point detection, ranking, the tour planner, narration and the React viewer land milestone by milestone (see [PLAN.md](PLAN.md)). The design is in [docs/DESIGN.md](docs/DESIGN.md).

## What works today

- Repository scan: gitignore-aware, size-limited, language detection for TypeScript/JavaScript, Python, Java, Go and Rust.
- Parsing: symbols (classes, functions, methods, interfaces, structs, traits) and references (imports, calls, inheritance, instantiation), cached by content hash and parsed in parallel.
- Resolution: imports resolved per language (relative paths and `tsconfig` paths, Python packages, Java packages, Go modules, Rust `crate::` paths) and a dependency graph of calls, inheritance and instantiation. Every link carries a confidence level; ambiguous references are reported, never guessed.

## Install

Requires Python 3.11 or newer.

```sh
git clone https://github.com/arinjaysaxena/codetour-gen
cd codetour-gen
uv sync
uv run codetour --help
```

## Usage

```sh
uv run codetour scan path/to/repo            # list the files the engine would analyse
uv run codetour scan path/to/repo --json
uv run codetour stats path/to/repo           # parse and count symbols and references
```

## Development

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Tests use the fixture repositories in `tests/fixtures/repos` (FastAPI, Express, Spring Boot, Go CLI, Rust axum) and never need a network or an API key.

## License

MIT
