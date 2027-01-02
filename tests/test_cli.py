from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from codetour import __version__
from codetour.cli import app

runner = CliRunner()


def test_version_flag() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert f"codetour {__version__}" in result.output


def test_scan_prints_a_language_summary(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    (tmp_path / "b.go").write_text("package main\n", encoding="utf-8")
    result = runner.invoke(app, ["scan", str(tmp_path)])
    assert result.exit_code == 0
    assert "2 files (1 go, 1 python)" in result.output


def test_scan_json_output_is_machine_readable(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    result = runner.invoke(app, ["scan", str(tmp_path), "--json"])
    payload = json.loads(result.output)
    assert payload["files"] == ["a.py"]
    assert payload["languages"] == {"python": 1}
    assert payload["truncated"] is False


def test_scan_rejects_a_missing_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path / "nope")])
    assert result.exit_code == 2


def test_stats_reports_symbols_and_references_and_uses_the_cache(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text(
        "def f():\n    return g()\n\ndef g():\n    pass\n", encoding="utf-8"
    )
    first = runner.invoke(app, ["stats", str(tmp_path), "--workers", "1"])
    assert first.exit_code == 0
    assert "Parsed 1 files (python)" in first.output
    assert "2 symbols · 1 references" in first.output
    assert (tmp_path / ".codetour" / "cache").is_dir()

    second = runner.invoke(app, ["stats", str(tmp_path), "--no-cache"])
    assert second.exit_code == 0
    assert "2 symbols · 1 references" in second.output


def test_stats_json_breaks_counts_down_by_language(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text(
        "def f():\n    return g()\n\ndef g():\n    pass\n", encoding="utf-8"
    )
    (tmp_path / "b.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    (tmp_path / "broken.py").write_text("def (:\n", encoding="utf-8")
    result = runner.invoke(app, ["stats", str(tmp_path), "--json", "--no-cache", "--workers", "1"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["files"] == 3
    assert payload["languages"]["python"]["files"] == 2
    assert payload["languages"]["python"]["symbols"] >= 2
    assert payload["languages"]["go"] == {"files": 1, "symbols": 1, "references": 0}
    assert payload["syntax_error_files"] == ["broken.py"]
    assert payload["failures"] == []
    assert payload["truncated"] is False
    assert payload["symbols"] == sum(v["symbols"] for v in payload["languages"].values())


def test_stats_rejects_a_missing_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["stats", str(tmp_path / "nope")])
    assert result.exit_code == 2


FIXTURE_REPOS = Path(__file__).parent / "fixtures" / "repos"


def test_json_prints_a_valid_narrated_tour() -> None:
    result = runner.invoke(app, ["json", str(FIXTURE_REPOS / "go-cli"), "--no-cache"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["schema_version"] == 1
    assert data["repo"] == "go-cli"
    assert data["chapters"][0]["kind"] == "entry"
    assert all(s["narration"]["source"] == "template" for c in data["chapters"] for s in c["stops"])


def test_json_writes_a_file_and_respects_depth(tmp_path: Path) -> None:
    quick = tmp_path / "quick.json"
    deep = tmp_path / "deep.json"
    repo = str(FIXTURE_REPOS / "spring-boot-app")
    for depth, target in (("quick", quick), ("deep", deep)):
        result = runner.invoke(
            app, ["json", repo, "-o", str(target), "--depth", depth, "--no-cache"]
        )
        assert result.exit_code == 0, result.output
        assert f"→ {target}" in result.output
    assert json.loads(quick.read_text(encoding="utf-8"))["depth"] == "quick"
    assert (
        json.loads(quick.read_text(encoding="utf-8"))["stats"]["stops"]
        <= json.loads(deep.read_text(encoding="utf-8"))["stats"]["stops"]
    )


def test_json_falls_back_to_templates_when_the_model_is_unreachable() -> None:
    result = runner.invoke(
        app,
        [
            "json",
            str(FIXTURE_REPOS / "go-cli"),
            "--no-cache",
            "--model",
            "m",
            "--base-url",
            "http://127.0.0.1:1/v1",
        ],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert all(s["narration"]["source"] == "template" for c in data["chapters"] for s in c["stops"])
    assert "model unreachable" in result.output


def test_json_rejects_a_missing_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["json", str(tmp_path / "nope")])
    assert result.exit_code == 2
    assert "is not a directory" in result.output


def test_scan_exclude_option_and_codetourignore(tmp_path: Path) -> None:
    for rel in ("a.py", "gen/b.py", "docs/c.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".codetourignore").write_text("docs/\n", encoding="utf-8")
    result = runner.invoke(app, ["scan", str(tmp_path), "--exclude", "gen/", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["files"] == ["a.py"]


def test_scan_include_option_restricts_to_a_subtree(tmp_path: Path) -> None:
    for rel in ("a.py", "svc/b.py", "svc/gen/c.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n", encoding="utf-8")
    args = ["scan", str(tmp_path), "--include", "svc/", "--exclude", "gen/", "--json"]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["files"] == ["svc/b.py"]


def test_name_option_replaces_the_directory_name_in_json_and_markdown(tmp_path: Path) -> None:
    repo = str(FIXTURE_REPOS / "go-cli")
    result = runner.invoke(app, ["json", repo, "--no-cache", "--name", "  Acme CLI  "])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["repo"] == "Acme CLI"

    target = tmp_path / "tour.md"
    result = runner.invoke(
        app, ["markdown", repo, "--no-cache", "--name", "Acme CLI", "-o", str(target)]
    )
    assert result.exit_code == 0, result.output
    assert target.read_text(encoding="utf-8").startswith("# Acme CLI: a guided tour\n")


def test_name_option_names_the_codetour_file(tmp_path: Path) -> None:
    repo = str(FIXTURE_REPOS / "go-cli")
    result = runner.invoke(
        app, ["export", repo, "--no-cache", "--name", "Acme CLI", "-o", str(tmp_path / "out")]
    )
    assert result.exit_code == 0, result.output
    texts = [p.read_text(encoding="utf-8") for p in tmp_path.rglob("*.tour")]
    assert texts, result.output
    assert all('"title": "Acme CLI: overview"' in t for t in texts)


def test_name_option_rejects_a_blank_name() -> None:
    repo = str(FIXTURE_REPOS / "go-cli")
    result = runner.invoke(app, ["json", repo, "--no-cache", "--name", "   "])
    assert result.exit_code == 2
    assert "must not be blank" in result.output


FIXTURES = Path(__file__).parent / "fixtures" / "repos"


def test_entries_lists_routes_of_a_fixture_repository() -> None:
    result = runner.invoke(app, ["entries", str(FIXTURES / "fastapi-service"), "--no-cache"])
    assert result.exit_code == 0
    assert "http" in result.output
    assert "[fastapi]" in result.output
    assert result.output.strip().splitlines()[-1].endswith("entry points")


def test_entries_json_can_be_filtered_by_kind() -> None:
    repo = str(FIXTURES / "go-cli")
    everything = json.loads(runner.invoke(app, ["entries", repo, "--json", "--no-cache"]).output)
    assert everything
    only_cli = json.loads(
        runner.invoke(app, ["entries", repo, "--json", "--no-cache", "--kind", "cli"]).output
    )
    assert only_cli
    assert {e["kind"] for e in only_cli} == {"cli"}
    assert len(only_cli) <= len(everything)
    assert {"kind", "framework", "path", "line", "label", "detector"} <= set(only_cli[0])


def test_entries_says_so_when_there_are_none(tmp_path: Path) -> None:
    (tmp_path / "lib.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    result = runner.invoke(app, ["entries", str(tmp_path), "--no-cache"])
    assert result.exit_code == 0
    assert "No entry points found." in result.output


def test_entries_rejects_a_missing_directory(tmp_path: Path) -> None:
    assert runner.invoke(app, ["entries", str(tmp_path / "nope")]).exit_code == 2


def test_ranking_lists_symbols_with_score_components() -> None:
    repo = str(FIXTURES / "fastapi-service")
    rows = json.loads(runner.invoke(app, ["ranking", repo, "--json", "--no-cache"]).output)
    assert rows
    assert {"id", "path", "score", "pagerank", "fan_in", "churn", "docs"} <= set(rows[0])
    scores = [r["score"] for r in rows]
    assert scores == sorted(scores, reverse=True)


def test_ranking_files_respects_top() -> None:
    repo = str(FIXTURES / "fastapi-service")
    rows = json.loads(
        runner.invoke(
            app, ["ranking", repo, "--files", "--top", "2", "--json", "--no-cache"]
        ).output
    )
    assert 0 < len(rows) <= 2
    assert all(r["id"] == r["path"] for r in rows)


def test_ranking_prints_a_table_and_rejects_a_missing_directory(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ranking", str(FIXTURES / "go-cli"), "--no-cache", "--top", "3"])
    assert result.exit_code == 0
    assert result.output.splitlines()[0].split()[:2] == ["score", "rank"]
    assert runner.invoke(app, ["ranking", str(tmp_path / "nope")]).exit_code == 2


def _call_chain(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text(
        "from b import mid\n\ndef top():\n    return mid()\n", encoding="utf-8"
    )
    (tmp_path / "b.py").write_text(
        "from c import leaf\n\ndef mid():\n    return leaf()\n", encoding="utf-8"
    )
    (tmp_path / "c.py").write_text("def leaf():\n    return 1\n", encoding="utf-8")


def test_callers_json_lists_both_directions(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    result = runner.invoke(app, ["callers", "mid", str(tmp_path), "--json", "--no-cache"])
    assert result.exit_code == 0
    (item,) = json.loads(result.output)
    assert item["id"] == "b.py::mid"
    assert [c["id"] for c in item["callers"]] == ["a.py::top"]
    assert [c["id"] for c in item["callees"]] == ["c.py::leaf"]
    assert item["callers"][0]["line"] == 4


def test_callers_prints_a_readable_report_and_accepts_a_symbol_id(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    result = runner.invoke(app, ["callers", "c.py::leaf", str(tmp_path), "--no-cache"])
    assert result.exit_code == 0
    assert "c.py::leaf  (function, c.py:1)" in result.output
    assert "b.py::mid  line 4  [high]" in result.output
    assert "calls: nothing" in result.output


def test_callers_rejects_an_unknown_symbol_and_a_missing_directory(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    unknown = runner.invoke(app, ["callers", "nope", str(tmp_path), "--no-cache"])
    assert unknown.exit_code == 1
    assert "no symbol matches" in unknown.output
    assert runner.invoke(app, ["callers", "x", str(tmp_path / "gone")]).exit_code == 2


def test_unused_lists_symbols_nothing_uses(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    (tmp_path / "d.py").write_text(
        "from c import leaf\n\nclass Orphan:\n    def run(self):\n        return 1\n\n"
        "def main():\n    return leaf()\n\ndef _spare():\n    return 2\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["unused", str(tmp_path), "--json", "--no-cache"])
    assert result.exit_code == 0
    rows = json.loads(result.stdout)
    assert [r["id"] for r in rows] == ["a.py::top", "d.py::Orphan", "d.py::_spare"]
    assert rows[0]["line"] == 3
    assert rows[1]["kind"] == "class"
    with_methods = runner.invoke(
        app, ["unused", str(tmp_path), "--methods", "--json", "--no-cache"]
    )
    assert "d.py::Orphan.run" in [r["id"] for r in json.loads(with_methods.stdout)]


def test_unused_prints_a_report_and_handles_clean_and_missing_directories(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text("def only():\n    return 1\n\nonly()\n", encoding="utf-8")
    (tmp_path / "t.py").write_text(
        "def a():\n    return b()\n\ndef b():\n    return a()\n", encoding="utf-8"
    )
    clean = runner.invoke(app, ["unused", str(tmp_path), "--no-cache"])
    assert clean.exit_code == 0
    assert clean.stdout.strip() == "No unused symbols found."
    (tmp_path / "u.py").write_text("def lonely():\n    return 3\n", encoding="utf-8")
    listed = runner.invoke(app, ["unused", str(tmp_path), "--no-cache"])
    assert "u.py:1  u.py::lonely  [function, exported]" in listed.stdout
    assert "1 symbols with no callers, instantiations or subclasses" in listed.stdout
    assert runner.invoke(app, ["unused", str(tmp_path / "gone")]).exit_code == 2


def test_unused_and_orphans_check_fail_only_when_something_is_found(tmp_path: Path) -> None:
    (tmp_path / "x.py").write_text(
        "def only():\n    return 1\n\nif __name__ == '__main__':\n    only()\n", encoding="utf-8"
    )
    for command in ("unused", "orphans"):
        clean = runner.invoke(app, [command, str(tmp_path), "--no-cache", "--check"])
        assert clean.exit_code == 0, command
    (tmp_path / "u.py").write_text("def lonely():\n    return 3\n", encoding="utf-8")
    for command in ("unused", "orphans"):
        plain = runner.invoke(app, [command, str(tmp_path), "--no-cache"])
        assert plain.exit_code == 0, command
        failed = runner.invoke(app, [command, str(tmp_path), "--no-cache", "--check"])
        assert failed.exit_code == 1, command
        assert "u.py" in failed.stdout
        as_json = runner.invoke(app, [command, str(tmp_path), "--no-cache", "--check", "--json"])
        assert as_json.exit_code == 1, command
        assert json.loads(as_json.stdout)


def test_orphans_lists_files_nothing_else_uses(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "used.py").write_text("def helper():\n    return 1\n", encoding="utf-8")
    (tmp_path / "pkg" / "dead.py").write_text("def spare():\n    return 2\n", encoding="utf-8")
    (tmp_path / "app.py").write_text(
        "from pkg.used import helper\n\ndef run():\n    return helper()\n\n"
        "if __name__ == '__main__':\n    run()\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["orphans", str(tmp_path), "--json", "--no-cache"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == [{"path": "pkg/dead.py", "symbols": 1}]
    text = runner.invoke(app, ["orphans", str(tmp_path), "--no-cache"])
    assert "pkg/dead.py  [1 symbols]" in text.stdout
    assert "1 files that nothing else uses" in text.stdout


def test_orphans_handles_clean_and_missing_directories(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("def x():\n    return 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("from a import x\n\nx()\n", encoding="utf-8")
    (tmp_path / "main.py").write_text(
        "from b import *\n\nif __name__ == '__main__':\n    print(1)\n", encoding="utf-8"
    )
    clean = runner.invoke(app, ["orphans", str(tmp_path), "--no-cache"])
    assert clean.exit_code == 0
    assert "a.py" not in clean.stdout
    assert runner.invoke(app, ["orphans", str(tmp_path / "gone")]).exit_code == 2


def test_cycles_reports_files_that_import_each_other(tmp_path: Path) -> None:
    for name, other in (("a", "b"), ("b", "c"), ("c", "a")):
        (tmp_path / f"{name}.py").write_text(
            f"import {other}\n\ndef f{name}():\n    return {other}.f{other}()\n", encoding="utf-8"
        )
    (tmp_path / "d.py").write_text("import a\n", encoding="utf-8")
    result = runner.invoke(app, ["cycles", str(tmp_path), "--json", "--no-cache"])
    assert result.exit_code == 0
    (group,) = json.loads(result.stdout)
    assert group["files"] == ["a.py", "b.py", "c.py"]
    assert group["loop"] == ["a.py", "b.py", "c.py", "a.py"]
    text = runner.invoke(app, ["cycles", str(tmp_path), "--no-cache"])
    assert "cycle 1: 3 files" in text.stdout
    assert "loop: a.py -> b.py -> c.py -> a.py" in text.stdout
    assert "1 import cycles" in text.stdout
    assert runner.invoke(app, ["cycles", str(tmp_path), "--check", "--no-cache"]).exit_code == 1


def test_cycles_is_clean_for_a_chain_and_rejects_a_missing_directory(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    result = runner.invoke(app, ["cycles", str(tmp_path), "--check", "--no-cache"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "No import cycles found."
    assert runner.invoke(app, ["cycles", str(tmp_path / "gone")]).exit_code == 2


def test_imports_lists_both_directions_with_lines(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    result = runner.invoke(app, ["imports", "b.py", str(tmp_path), "--json", "--no-cache"])
    assert result.exit_code == 0
    report = json.loads(result.stdout)
    assert report["path"] == "b.py"
    assert [(i["path"], i["line"]) for i in report["imports"]] == [("c.py", 1)]
    assert [(i["path"], i["line"]) for i in report["imported_by"]] == [("a.py", 1)]
    text = runner.invoke(app, ["imports", "./c.py", str(tmp_path), "--no-cache"])
    assert text.exit_code == 0
    assert "imports: nothing" in text.stdout
    assert "b.py  line 1  [high]" in text.stdout


def test_imports_rejects_an_unknown_file_and_a_missing_directory(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    assert runner.invoke(app, ["imports", "nope.py", str(tmp_path), "--no-cache"]).exit_code == 1
    assert runner.invoke(app, ["imports", "a.py", str(tmp_path / "gone")]).exit_code == 2


def test_outline_lists_symbols_in_source_order_with_use_counts(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    (tmp_path / "e.py").write_text(
        "from c import leaf\n\nclass Box:\n    def run(self):\n        return leaf()\n\n"
        "def _helper():\n    return 1\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["outline", "./e.py", str(tmp_path), "--json", "--no-cache"])
    assert result.exit_code == 0
    report = json.loads(result.stdout)
    assert report["path"] == "e.py"
    assert [(s["name"], s["kind"], s["start_line"]) for s in report["symbols"]] == [
        ("Box", "class", 3),
        ("Box.run", "method", 4),
        ("_helper", "function", 7),
    ]
    assert report["symbols"][1]["end_line"] == 5
    assert [s["exported"] for s in report["symbols"]] == [True, True, False]
    leaf = runner.invoke(app, ["outline", "c.py", str(tmp_path), "--json", "--no-cache"])
    assert json.loads(leaf.stdout)["symbols"][0]["used_by"] == 2
    text = runner.invoke(app, ["outline", "e.py", str(tmp_path), "--no-cache"])
    assert "7-8  function  _helper  [private, used by 0]" in text.stdout


def test_outline_rejects_an_unknown_file_and_a_missing_directory(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    assert runner.invoke(app, ["outline", "nope.py", str(tmp_path), "--no-cache"]).exit_code == 1
    assert runner.invoke(app, ["outline", "a.py", str(tmp_path / "gone")]).exit_code == 2


def test_impact_follows_callers_transitively_up_to_depth(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    result = runner.invoke(app, ["impact", "leaf", str(tmp_path), "--json", "--no-cache"])
    assert result.exit_code == 0
    (item,) = json.loads(result.stdout)
    assert [(a["id"], a["distance"]) for a in item["affected"]] == [
        ("b.py::mid", 1),
        ("a.py::top", 2),
    ]
    assert item["files"] == ["a.py", "b.py"]
    shallow = runner.invoke(
        app, ["impact", "c.py::leaf", str(tmp_path), "--depth", "1", "--json", "--no-cache"]
    )
    assert [a["id"] for a in json.loads(shallow.stdout)[0]["affected"]] == ["b.py::mid"]
    text = runner.invoke(app, ["impact", "leaf", str(tmp_path), "--no-cache"])
    assert "2 symbols in 2 files within 3 hops, 0 entry points" in text.stdout
    top = runner.invoke(app, ["impact", "top", str(tmp_path), "--no-cache"])
    assert "nothing depends on it" in top.stdout


def test_impact_survives_call_cycles_and_marks_entry_points(tmp_path: Path) -> None:
    (tmp_path / "loop.py").write_text(
        "def ping():\n    return pong()\n\ndef pong():\n    return ping()\n", encoding="utf-8"
    )
    (tmp_path / "main.py").write_text(
        "from loop import ping\n\ndef main():\n    return ping()\n\n"
        "if __name__ == '__main__':\n    main()\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["impact", "pong", str(tmp_path), "--json", "--no-cache"])
    (item,) = json.loads(result.stdout)
    assert [a["id"] for a in item["affected"]][:2] == ["loop.py::ping", "main.py::main"]
    assert "loop.py::pong" not in [a["id"] for a in item["affected"]]


def test_impact_rejects_an_unknown_symbol_and_a_missing_directory(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    assert runner.invoke(app, ["impact", "nope", str(tmp_path), "--no-cache"]).exit_code == 1
    assert runner.invoke(app, ["impact", "leaf", str(tmp_path / "gone")]).exit_code == 2


def test_route_prints_the_shortest_chain_between_two_symbols(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    result = runner.invoke(app, ["route", "top", "leaf", str(tmp_path), "--json", "--no-cache"])
    assert result.exit_code == 0
    (item,) = json.loads(result.stdout)
    assert [(s["from"], s["to"]) for s in item["steps"]] == [
        ("a.py::top", "b.py::mid"),
        ("b.py::mid", "c.py::leaf"),
    ]
    assert item["steps"][0]["line"] == 4
    text = runner.invoke(app, ["route", "top", "c.py::leaf", str(tmp_path), "--no-cache"])
    assert "a.py::top -> c.py::leaf  (2 hops)" in text.stdout


def test_route_prefers_the_shorter_of_two_chains(tmp_path: Path) -> None:
    (tmp_path / "m.py").write_text(
        "def goal():\n    return 1\n\ndef slow():\n    return goal()\n\n"
        "def via():\n    return slow()\n\ndef start():\n    via()\n    return goal()\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["route", "start", "goal", str(tmp_path), "--json", "--no-cache"])
    (item,) = json.loads(result.stdout)
    assert len(item["steps"]) == 1


def test_route_exits_1_when_there_is_no_chain_or_no_symbol(tmp_path: Path) -> None:
    _call_chain(tmp_path)
    backwards = runner.invoke(app, ["route", "leaf", "top", str(tmp_path), "--no-cache"])
    assert backwards.exit_code == 1
    assert "c.py::leaf does not reach a.py::top" in backwards.stdout
    assert runner.invoke(app, ["route", "nope", "top", str(tmp_path), "--no-cache"]).exit_code == 1
    assert runner.invoke(app, ["route", "top", "nope", str(tmp_path), "--no-cache"]).exit_code == 1
    assert runner.invoke(app, ["route", "top", "leaf", str(tmp_path / "gone")]).exit_code == 2
