# codetour-gen plan

Status: v1.0.0 released; working on roadmap. Spec: [docs/DESIGN.md](docs/DESIGN.md).

v0.1 was a JavaScript prototype. v1 is a Python analysis engine on tree-sitter (TS/JS, Python, Java, Go, Rust) with a cross-file reference graph, framework-aware entry detection, PageRank + git-churn ranking, a chaptered tour planner, grounded narration, a React viewer and CodeTour export.

Rules for v1:
- Work through the milestones in order; one or two tasks per working session, each a complete, tested change.
- v1 ships only when **every acceptance criterion** below passes and not before **2026-12-10**.
- After v1 ships, keep going down the Roadmap section. There is always a next task.

## Milestone 1: Python foundation (2026-12-06)
- [x] `pyproject.toml` (hatchling), `codetour` package, typer CLI skeleton, ruff, mypy strict, pytest; CI on Python 3.11/3.12/3.13
- [x] Repo walker (gitignore-aware, size limits), language detection, content-hash parse cache
- [x] Fixture repositories under `tests/fixtures/repos/` (FastAPI, Express, Spring Boot, Go CLI, Rust axum)

## Milestone 2: parsing (2026-12-07)
- [x] tree-sitter queries for Python and TS/JS: definitions and references, with tests per query
- [x] tree-sitter queries for Java, Go and Rust, with tests per query
- [x] Parallel parsing with a process pool

## Milestone 3: graph (2026-12-08)
- [x] Symbol table and import resolution per language (relative paths, tsconfig paths, Python packages, Java packages, Go modules)
- [x] Call, inheritance and instantiation edges with confidence levels; networkx graph
- [x] Delete the JavaScript prototype (repo is Python + viewer TypeScript only)

## Milestone 4: entry points + ranking (2026-12-09)
- [x] Entry detectors from the DESIGN.md table, each with a fixture test
- [x] Importance ranking: PageRank, fan-in, git churn, doc mentions; exclusions for tests, generated and vendored code

## Milestone 5: planner + narration (2026-12-10)
- [x] Chaptered planner (entry, flow, core domain, infrastructure), stop trimming, depth levels
- [x] Grounded narration with pydantic validation and an identifier check; deterministic template fallback
- [x] `tour.json` schema (versioned) and golden tours for every fixture repository

## Milestone 6: viewer (2026-12-11)
- [x] Vite + React + TypeScript viewer: chapter sidebar, keyboard navigation, Shiki code pane, narration, deep links, themes
- [x] ELK dependency minimap with current-stop highlight
- [x] Bundle the viewer into the Python package; `codetour build` writes a static site; Playwright smoke test

## Milestone 7: exports + serve (2026-12-12)
- [x] CodeTour `.tour` export compatible with the VS Code extension
- [x] `codetour serve`, `codetour json`; GitHub Pages deployment guide
- [x] Opt-in benchmark on real open-source repositories (`make bench`)

## Milestone 8: v1 release (2026-12-14)
- [x] README rewrite with a screenshot of a real tour, install (`pipx`), CLI reference, how it works, supported frameworks
- [x] CHANGELOG, version 1.0.0, PyPI-ready build, release notes

### v1 acceptance criteria
- [x] No JavaScript prototype left; `mypy --strict` and ruff clean; viewer type-check clean
- [x] Golden tours stable for all five fixture repositories
- [x] Every entry detector covered by a fixture test
- [x] Narration never contains identifiers missing from the symbol table (tested with a fake model)
- [x] Generated `.tour` file loads in the CodeTour schema validator
- [x] Parsing a 2,000-file fixture finishes in under 10 s in CI
- [x] CI green on Python 3.11, 3.12 and 3.13

## Roadmap (after v1, keep working down this list)
- [x] Tours for a specific question ("how does checkout work?") via graph search
- [x] Diff tours: explain what a PR changes in terms of the tour
- [x] More languages: C#, Kotlin, PHP
- [x] Incremental rebuilds on file change (`codetour watch`)
- [x] Tour quality metrics (coverage of top-ranked symbols, chapter balance)
- [x] Ruby support: parsing, `require`/`require_relative` resolution, Rails and Sinatra entry points, fixture tour
- [x] Markdown export (`codetour markdown`): the tour as one document with code excerpts, for pull requests and wikis
- [x] Swift support: parsing, import resolution, SwiftUI and Vapor entry points, fixture tour
- [x] Narration cache: reuse model replies for unchanged stops across rebuilds
- [x] Exclude files from a tour: `.codetourignore` and a repeatable `--exclude` option
- [x] Tour one part of a monorepo: a repeatable `--include` option that keeps only matching files
- [x] Keep committed tours honest: `codetour verify` checks `.tour` files against the working tree and fails CI on stale steps
- [x] Repair stale committed tours: `codetour verify --fix` relocates steps whose symbol moved within its file
- [x] Show stale tour steps inline on pull requests: `codetour verify --github` emits GitHub Actions error annotations
- [x] Show stale tour steps in code scanning: `codetour verify --sarif <file>` writes a SARIF 2.1.0 log
- [x] `codetour verify` checks hand-written tours too: `directory` steps must exist and `pattern` steps must still match a line
- [x] Show tour check results on the GitHub job summary page: `codetour verify --summary <file>` appends a Markdown table
- [x] Show tour check results in CI test views: `codetour verify --junit <file>` writes a JUnit XML report
- [x] Show tour quality on the GitHub job summary page: `codetour quality --summary <file>` appends a Markdown table
- [x] Show tour quality in CI test views: `codetour quality --junit <file>` writes a JUnit XML report
- [x] Gate the other tour quality metrics: `codetour quality --min-entry-coverage` and `--min-balance`
- [x] More languages: C and C++ (one grammar; `#include` resolution, Crow and cpp-httplib routes)
- [x] Scala support: parsing, package import resolution, `App`/`IOApp`/`main`, http4s and Scalatra entry points, fixture tour
- [x] Elixir support: parsing, module-path import resolution, `use Application`/`Mix.Task`, Phoenix and Plug routes, fixture tour
- [x] Catch tours that got worse: `codetour quality --baseline <file>` fails on a drop in any coverage metric or the balance
- [x] Lua support: parsing, `require` resolution through `package.path`, scripts, LOVE and Lapis entry points, fixture tour
- [x] Dart support: parsing, `package:` and relative import resolution through `pubspec.yaml`, `main`/Flutter, shelf_router and Dart Frog entry points, fixture tour
- [x] Zig support: parsing, `@import` file resolution, `main`, http.zig entry points, fixture tour
- [x] Haskell support: parsing, module-path import resolution, `main`, Scotty entry points, fixture tour
- [x] Julia support: parsing, `include` and module-file import resolution, `PROGRAM_FILE`/`@main`, Oxygen and Genie entry points, fixture tour
- [x] OCaml support: parsing, module-name file resolution (`open`, qualified paths, `module M = ...`), `let () =`, Dream and Opium entry points, fixture tour
- [x] Perl support: parsing, `use`/`require` resolution through `lib/`, scripts, Mojolicious and Dancer2 entry points, fixture tour
- [x] Bash support: parsing, `source` and `.` resolution (beside the script, from the repository root, computed paths by their literal tail), shell script entry points, fixture tour
- [x] F# support: parsing, resolution of `open` and qualified names against the namespaces and modules files declare, `[<EntryPoint>]`, Giraffe, Saturn and Falco entry points, fixture tour
- [x] Show unmet tour quality gates as GitHub Actions annotations: `codetour quality --github`
- [x] Show unmet tour quality gates in code scanning: `codetour quality --sarif <file>` writes a SARIF 2.1.0 log
- [x] Find a stop in a long tour: a sidebar filter (`/` focuses it, Escape clears) over stop number, name, kind, file and entry point
- [x] List the viewer's keyboard shortcuts: a `?` help dialog
- [x] Gate the share of top-ranked files a tour touches: `codetour quality --min-file-coverage`
- [x] Resume where you left off: the viewer remembers read stops per tour in local storage, shows "N of M read" and has a reset button
- [x] Jump to the next unread stop in the viewer: `u` moves to the first stop not yet read, wrapping around the tour
- [x] Reopen where you left off: with no deep link, the viewer opens a tour that was started at its first unread stop
- [x] Share a stop: a `Copy link` button and the `c` key copy the stop's deep link, with a confirmation (or a notice when the browser refuses)
- [x] Walk back through unread stops: `Shift+U` jumps to the previous unread stop, wrapping to the end
- [x] Come back to a stop later: the `m` key and a `Mark unread`/`Mark read` button flip the current stop, so `u` and reopening the tour return to it
- [x] See progress per chapter: the sidebar shows `read/total` beside each chapter heading, counted over the whole chapter even while the filter is active
- [x] Name the tour: `--name` sets the repository name shown in the site, JSON, Markdown and `.tour` output
- [x] Mark a whole chapter read or unread: a button beside each sidebar chapter heading, counted over the whole chapter
- [x] Hide what you have read: an `Unread only` toggle in the viewer sidebar lists only unread stops (the open stop stays), and says so once every stop is read
- [x] Keep your own notes on a stop: a `Your notes` box in the viewer saves per stop in local storage, and a `✎` marker in the sidebar shows which stops have one
- [x] Take your notes with you: an `Export notes` button in the viewer downloads them as a Markdown file, one section per noted stop in tour order
- [x] Bring notes back in: an `Import notes` button in the viewer reads an exported notes file into the matching stops, skipping sections from another tour and never overwriting or duplicating an existing note
- [x] Find the stops you annotated: a `Noted only` toggle in the viewer sidebar lists only stops with a note, and says so when there are none
- [x] Hop between your annotations: `n` and `Shift+N` jump to the next and previous stop with a note, wrapping around
- [x] Search what a stop says: the sidebar filter also matches words in the narration summary and watch-outs
- [x] `codetour stats --json`: per-language symbol and reference counts, syntax-error files and parse failures as machine-readable output
- [x] `codetour entries`: list the detected entry points, filter by `--kind`, machine-readable with `--json`
- [x] `codetour ranking`: list the top symbols (or `--files`) with the PageRank, fan-in, churn and docs components behind the order, machine-readable with `--json`
- [x] `codetour callers SYMBOL`: who calls a symbol and what it calls, with line and confidence, machine-readable with `--json`
- [x] `codetour unused`: list functions and classes nothing calls, instantiates or extends, machine-readable with `--json`
- [x] `codetour cycles`: list groups of files that import each other with one concrete import loop each, `--check` fails CI, machine-readable with `--json`
- [x] `codetour imports FILE`: the files a file imports and the files that import it, with line and confidence, machine-readable with `--json`
- [x] `codetour outline FILE`: the symbols a file defines in source order with kind, line range, visibility and use counts, machine-readable with `--json`
- [x] `codetour impact SYMBOL`: what a change can reach: direct and indirect callers by distance within `--depth` hops, the files they live in and the entry points among them, machine-readable with `--json`
- [x] `codetour route FROM TO`: the shortest chain of calls, instantiations and subclassing between two symbols, with the line of each hop, machine-readable with `--json`
- [x] `codetour orphans`: list files nothing else uses, machine-readable with `--json`
- [x] Gate dead code in CI: `codetour unused --check` and `codetour orphans --check` exit 1 when anything is found
