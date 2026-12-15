# Changelog

## Unreleased

### Added
- `codetour quality --junit <file>` writes a JUnit XML report with one `importance coverage` test case that fails when `--min-coverage` is set and not met, and carries the full metric report as its output, so CI test views show the gate. It is written whether or not the gate fails; an unwritable path exits 2 and exit codes are otherwise unchanged.
- `codetour quality --summary <file>` appends the quality report as Markdown (a metric table, the `--min-coverage` verdict when a gate is set, and the highest-ranked skipped symbols) to a file such as `$GITHUB_STEP_SUMMARY`. It appends rather than overwrites and is written even when the gate fails; an unwritable file exits 2.
- `codetour verify --junit <file>` writes a JUnit XML report with one test case per `.tour` file, failed with its stale steps listed, so CI systems that read test results show which tours rotted. Markup is escaped and characters XML cannot carry are dropped; an unwritable path exits 2 and exit codes are otherwise unchanged.
- `codetour verify --summary <file>` appends a Markdown report (a table of stale steps by tour file, or a note that all steps are current) to a file, so a workflow can pass `$GITHUB_STEP_SUMMARY` and show the result on the job summary page. The file is appended to, never truncated; an unwritable path exits 2; exit codes are otherwise unchanged.
- `codetour verify` now checks hand-written tours: a `directory` step fails when the directory is gone, invalid or outside the repository, and a `pattern` step (a step with no line) fails when its regex is invalid or matches no line of its file.
- `codetour verify --sarif <file>` writes the stale or malformed steps as a SARIF 2.1.0 log (one `stale-tour-step` result per problem, located on its `.tour` file; an empty log when all steps are current) for upload to GitHub code scanning. It is written whether or not problems are found, and exit codes are unchanged; an unwritable path exits 2.
- `codetour verify --github`: prints each stale or malformed step as a GitHub Actions `::error` annotation on its `.tour` file (workflow-command characters escaped), so a pull request shows the problem inline. Cannot be combined with `--json`.
- `codetour verify --fix`: moves a step whose symbol is now defined on exactly one other line of the same file (code added or removed above it), then verifies. Ambiguous matches, deleted files and files shorter than the step are never guessed at and still fail the check.
- `codetour verify [path|file.tour] [--json]`: checks committed `.tour` files against the working tree and exits 1 when a step points at a deleted file, a line range past the end of a file, a path outside the repository, or a symbol that is no longer in the lines the step shows. Meant for CI so a committed tour does not silently rot. Steps whose title names no symbol (files, routes) are checked for file and range only.
- Tours of one part of a repository: a repeatable `--include PATTERN` option (`.gitignore` syntax, e.g. `--include services/api/`) on every command that scans keeps only matching files, so a monorepo can be toured service by service. It is applied after `.codetourignore` and `--exclude`, never counts files outside it toward `--max-files`, and `watch` ignores edits outside it.
- Excluding files from a tour: a `.codetourignore` file at the repository root (`.gitignore` syntax, including `!` negation) and a repeatable `--exclude PATTERN` option on every command that scans (`scan`, `stats`, `build`, `watch`, `quality`, `json`, `export`, `markdown`). Excluded files are skipped before parsing, never count toward `--max-files`, and `watch` ignores edits to them.
- Swift: parsing (structs, classes, actors, enums, protocols, extensions, initializers, `private`/`fileprivate` visibility, attributes), module imports resolved to SwiftPM targets (`Sources/<Module>/`, with a plain directory of the module's name as a medium-confidence fallback; Foundation, SwiftUI and other system modules stay external), calls to a type's own members without `self`, entry detection (`@main`, `@UIApplicationMain`, `main.swift`, Vapor `app.get`/`post`/... routes) and syntax highlighting in the viewer. A Vapor fixture repository and golden tour cover it. Known limits: Swift's syntax does not tell a superclass from a protocol, so every inherited type counts as implemented; Vapor routes are not linked to the handlers named in `use:`; names inside one module are bound by unique name since Swift needs no import for them.
- Narration cache: model replies are kept in `.codetour/cache` and reused for any stop whose prompt (its code, callers, callees and the previous stop's summary) is unchanged, so rebuilding or watching a repository with a model only asks about what changed. The key includes the model and endpoint, only well-formed replies are stored, and every reused reply is checked against the current symbol table again. `--no-cache` turns it off. Editing a stop re-asks the stops after it only when its new summary differs.
- `codetour markdown [path] -o FILE`: the tour as one Markdown document (contents, chapters, narration, code excerpts quoted from the repository, callers and callees). Prints to stdout without `-o`; supports `--depth`, `--question` and `--base`.
- Ruby: parsing (classes, modules, methods, `private`/`protected` visibility, `include`/`extend` mixins), `require_relative` and load-path `require` resolution, entry detection (`__FILE__` guards, Rails `config/routes.rb` verbs and `resources` with `only`/`except`, Sinatra routes) and syntax highlighting in the viewer. A Rails fixture repository and golden tour cover it. Known limit: Rails routes are not linked to controller actions, and constants autoloaded by Zeitwerk (no `require`) are bound by repository-wide unique name only.
- `codetour quality [path]`: scores how well the overview tour covers the repository from the ranking alone (no model needed): share of the top-ranked symbols and files that are stops (also weighted by importance), entry points toured, chapter balance, and the highest-ranked symbols it skips. `--json` for machines, `--min-coverage F` to fail CI when importance coverage drops below a threshold, `--narrate` to also report how much a model wrote.
- `codetour watch`: builds the site, serves it locally and rebuilds when a source file changes. Edit bursts are coalesced into one rebuild, the parse cache keeps rebuilds to the files that changed, and a failed rebuild is reported without stopping the watcher. Changes are detected by polling, so it behaves the same on every OS; reload the page to see the new tour.
- C#, Kotlin and PHP: parsing, `using`/package/PSR-4 import resolution, entry detection (ASP.NET controllers and minimal APIs, Ktor, Spring in Kotlin, Laravel and Symfony routes, `Main`, `fun main`, `index.php`) and syntax highlighting in the viewer. Fixture repositories and golden tours cover each. Known limits: Kotlin's grammar mis-parses a class whose body is on the same line as its header, and C#/Kotlin/PHP namespaces are matched to directories by convention (medium confidence) when no PSR-4 map exists.
- Diff tours: `--base REV` on `build`, `json` and `export` tours the changed functions and classes since a git revision, plus the code that depends on them.
- Tours for a specific question: `-q/--question` on `build`, `json` and `export` tours the code matching the question and its call-graph neighbourhood, callers first.

## 1.0.0 - 2026-12-10

Complete rebuild as a Python analysis engine with a TypeScript/React viewer. The JavaScript prototype is removed.

### Added
- Repository scan (gitignore-aware, size-limited) and tree-sitter parsing for TypeScript/JavaScript, Python, Java, Go and Rust, with a content-hash parse cache and a process pool.
- Cross-file symbol resolution and a dependency graph with call, inheritance and instantiation edges and confidence levels.
- Framework-aware entry-point detection (program mains, CLIs, HTTP routes, UI roots, jobs).
- Ranking by PageRank, fan-in, git churn and doc mentions; chaptered tour planner with depth levels.
- Grounded narration (any OpenAI-compatible model, Ollama default) with an identifier check and a deterministic template fallback.
- Versioned `tour.json` schema and golden tours for five fixture repositories.
- React viewer: chapter sidebar, keyboard navigation, Shiki code pane, deep links, themes, ELK dependency minimap; bundled into the wheel.
- CLI: `scan`, `stats`, `build`, `json`, `export`, `serve`.
- CodeTour `.tour` export validated against the CodeTour schema; GitHub Pages deployment guide.
- Opt-in `make bench` on pinned open-source repositories.

### Known limitations
- Static analysis only; dynamic dispatch and reflection yield missing or low-confidence edges.
- No C#, Kotlin or PHP support yet.
