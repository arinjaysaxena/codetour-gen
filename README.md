# codetour-gen

Point it at a repository and get a guided tour: "start here, this is where requests enter, this is the core model...", built from real static analysis rather than a model's guess.

> **Status: v1 rebuild in progress.** The analysis engine is a Python package on tree-sitter. Parsing, the cross-file call graph, entry-point detection, ranking, the chaptered tour planner and narration work today; the React viewer and exports land milestone by milestone (see [PLAN.md](PLAN.md)). The design is in [docs/DESIGN.md](docs/DESIGN.md).

## What works today

- Repository scan: gitignore-aware, size-limited, language detection for TypeScript/JavaScript, Python, Java, Go and Rust.
- Parsing: symbols (classes, functions, methods, interfaces, structs, traits) and references (imports, calls, inheritance, instantiation), cached by content hash and parsed in parallel.
- Resolution: imports resolved per language (relative paths and `tsconfig` paths, Python packages, Java packages, Go modules, Rust `crate::` paths) and a dependency graph of calls, inheritance and instantiation. Every link carries a confidence level; ambiguous references are reported, never guessed.
- Entry points: program mains, CLI, HTTP, UI and job entries for the supported frameworks.
- Ranking: PageRank, fan-in, recency-weighted git churn and README/doc mentions, with tests, generated and vendored code excluded.
- Tour: 10-25 stops in four chapters (entry, flow, core domain, infrastructure) with trimmed code ranges, written to a versioned `tour.json`. Narration comes from any OpenAI-compatible model (Ollama by default) and every identifier is checked against the symbol table; without a model it is built from graph facts.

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
uv run codetour json path/to/repo -o tour.json --depth standard   # quick | standard | deep
CODETOUR_MODEL=llama3.2 uv run codetour json path/to/repo   # narrate with a local model
```

Model settings: `--model` / `CODETOUR_MODEL`, `--base-url` / `CODETOUR_BASE_URL` (default `http://localhost:11434/v1`) and `CODETOUR_API_KEY`. If the model cannot be reached, or invents identifiers, the affected stops fall back to the template narration and a warning is printed.

## Development

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Tests use the fixture repositories in `tests/fixtures/repos` (FastAPI, Express, Spring Boot, Go CLI, Rust axum) and never need a network or an API key.

## License

MIT
