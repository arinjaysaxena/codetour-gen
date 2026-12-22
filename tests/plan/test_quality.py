from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.pipeline import Analysis, analyse, build_tour
from codetour.plan import (
    Chapter,
    ChapterKind,
    Depth,
    Narration,
    Tour,
    TourQuality,
    format_quality,
    measure_tour,
    quality_annotation,
    quality_junit,
    quality_markdown,
    quality_sarif,
)

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"


@pytest.fixture(scope="module")
def fastapi() -> Analysis:
    return analyse(FIXTURES / "fastapi-service", use_git=False)


def _tour(analysis: Analysis, depth: Depth = Depth.STANDARD) -> Tour:
    return build_tour(analysis, depth)


def test_fixture_tour_covers_most_of_what_matters(fastapi: Analysis) -> None:
    quality = measure_tour(_tour(fastapi), fastapi.ranking, fastapi.entries)
    assert quality.stops == len(_tour(fastapi).stops)
    assert quality.top == len(fastapi.ranking.top_symbols(20))
    assert quality.symbols_toured <= quality.top
    assert quality.symbol_coverage == pytest.approx(quality.symbols_toured / quality.top, abs=1e-3)
    assert quality.importance_coverage >= quality.symbol_coverage - 0.2
    assert quality.entry_points > 0
    assert quality.entry_coverage == 1.0, "every detected entry point should be on the tour"
    assert 0.0 <= quality.chapter_balance <= 1.0
    assert quality.narrated_by_model == 0.0


def test_a_deeper_tour_never_covers_less(fastapi: Analysis) -> None:
    quick = measure_tour(_tour(fastapi, Depth.QUICK), fastapi.ranking, fastapi.entries)
    deep = measure_tour(_tour(fastapi, Depth.DEEP), fastapi.ranking, fastapi.entries)
    assert deep.symbols_toured >= quick.symbols_toured
    assert deep.importance_coverage >= quick.importance_coverage


def test_an_empty_tour_scores_zero_and_lists_what_it_missed(fastapi: Analysis) -> None:
    empty = Tour(
        repo="x", depth=Depth.STANDARD, stats=_tour(fastapi).stats.model_copy(), chapters=()
    )
    quality = measure_tour(empty, fastapi.ranking, fastapi.entries, top=3)
    assert quality.symbols_toured == 0
    assert quality.symbol_coverage == 0.0
    assert quality.importance_coverage == 0.0
    assert quality.entry_points_toured == 0
    assert len(quality.missed) == 3
    assert quality.chapter_balance == 1.0
    assert quality.largest_chapter_share == 0.0


def test_no_entry_points_means_no_entry_coverage(fastapi: Analysis) -> None:
    quality = measure_tour(_tour(fastapi), fastapi.ranking, [])
    assert quality.entry_coverage is None
    assert quality.entry_points == 0


def test_balance_penalises_a_lopsided_tour(fastapi: Analysis) -> None:
    tour = _tour(fastapi)
    stops = tour.stops
    lopsided = tour.model_copy(
        update={
            "chapters": (
                Chapter(kind=ChapterKind.ENTRY, title="a", stops=stops[:-1]),
                Chapter(kind=ChapterKind.FLOW, title="b", stops=stops[-1:]),
            )
        }
    )
    even = tour.model_copy(
        update={
            "chapters": (
                Chapter(kind=ChapterKind.ENTRY, title="a", stops=stops[: len(stops) // 2]),
                Chapter(kind=ChapterKind.FLOW, title="b", stops=stops[len(stops) // 2 :]),
            )
        }
    )
    skewed = measure_tour(lopsided, fastapi.ranking)
    flat = measure_tour(even, fastapi.ranking)
    assert skewed.chapter_balance < flat.chapter_balance
    assert skewed.largest_chapter_share > flat.largest_chapter_share
    assert flat.chapter_balance > 0.95


def test_counts_model_narrated_stops(fastapi: Analysis) -> None:
    tour = _tour(fastapi)
    narrated = [
        s.model_copy(update={"narration": Narration(summary="x", source="model")})
        for s in tour.stops
    ]
    swapped = tour.model_copy(
        update={"chapters": (Chapter(kind=ChapterKind.ENTRY, title="a", stops=tuple(narrated)),)}
    )
    assert measure_tour(swapped, fastapi.ranking).narrated_by_model == 1.0


def test_top_must_be_positive(fastapi: Analysis) -> None:
    with pytest.raises(ValueError, match="top"):
        measure_tour(_tour(fastapi), fastapi.ranking, top=0)


def test_format_quality_lists_metrics_and_skipped_symbols(fastapi: Analysis) -> None:
    quality = measure_tour(_tour(fastapi), fastapi.ranking, fastapi.entries, top=40)
    text = "\n".join(format_quality("fastapi-service", "standard", quality))
    assert text.startswith("Tour quality for fastapi-service (standard:")
    assert "top symbols toured" in text
    assert "entry points toured" in text
    assert "chapter balance" in text
    assert "narrated by a model" not in text


def test_quality_command_prints_a_report_and_json() -> None:
    runner = CliRunner()
    plain = runner.invoke(app, ["quality", str(FIXTURES / "go-cli"), "--no-cache"])
    assert plain.exit_code == 0, plain.output
    assert "Tour quality for go-cli" in plain.output
    as_json = runner.invoke(app, ["quality", str(FIXTURES / "go-cli"), "--no-cache", "--json"])
    assert as_json.exit_code == 0
    parsed = TourQuality.model_validate(json.loads(as_json.output))
    assert parsed.stops > 0


def test_quality_command_can_gate_on_coverage() -> None:
    runner = CliRunner()
    repo = str(FIXTURES / "go-cli")
    assert runner.invoke(app, ["quality", repo, "--no-cache", "--min-coverage", "0"]).exit_code == 0
    failing = runner.invoke(
        app, ["quality", repo, "--no-cache", "--min-coverage", "1", "--top", "200"]
    )
    assert failing.exit_code == 1
    assert "below --min-coverage" in failing.output


def test_quality_summary_appends_a_markdown_table(tmp_path: Path) -> None:
    runner = CliRunner()
    repo = str(FIXTURES / "go-cli")
    out = tmp_path / "nested" / "summary.md"
    first = runner.invoke(app, ["quality", repo, "--no-cache", "--summary", str(out)])
    assert first.exit_code == 0
    failing = runner.invoke(
        app,
        [
            "quality",
            repo,
            "--no-cache",
            "--top",
            "200",
            "--min-coverage",
            "1",
            "--summary",
            str(out),
        ],
    )
    assert failing.exit_code == 1  # the summary is written even when the gate fails
    text = out.read_text(encoding="utf-8")
    assert text.count("## Tour quality") == 2
    assert "| Importance coverage |" in text
    assert "**Gate failed:**" in text
    assert "**Gate passed:**" not in text
    assert "Highest ranked, skipped:" in text


def test_quality_summary_marks_a_passing_gate_and_escapes_cells(fastapi: Analysis) -> None:
    tour = build_tour(fastapi, Depth.STANDARD)
    result = measure_tour(tour, fastapi.ranking, fastapi.entries)
    text = quality_markdown("a|b", "standard", result, 0.0)
    assert "`a\\|b`" in text
    assert "**Gate passed:**" in text
    assert "Gate failed" not in text
    assert "Gate" not in quality_markdown("r", "standard", result)


def test_quality_summary_reports_an_unwritable_file(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x", encoding="utf-8")
    result = CliRunner().invoke(
        app,
        ["quality", str(FIXTURES / "go-cli"), "--no-cache", "--summary", str(blocked / "s.md")],
    )
    assert result.exit_code == 2
    assert "cannot write" in result.output


def test_quality_command_rejects_a_missing_directory(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["quality", str(tmp_path / "nope")])
    assert result.exit_code == 2


def test_quality_junit_fails_only_below_the_gate(fastapi: Analysis) -> None:
    from xml.etree import ElementTree

    result = measure_tour(_tour(fastapi), fastapi.ranking, fastapi.entries)
    passing = ElementTree.fromstring(quality_junit("a<b>&", "standard", result, 0.0))
    assert passing.get("failures") == "0"
    assert passing.find("testcase/failure") is None
    case = passing.find("testcase")
    assert case is not None
    assert "a<b>&" in (case.get("name") or "")
    output = passing.findtext("testcase/system-out") or ""
    assert "Tour quality for a<b>&" in output

    failing = ElementTree.fromstring(quality_junit("r", "deep", result, 1.01))
    assert failing.get("failures") == "1"
    failure = failing.find("testcase/failure")
    assert failure is not None
    assert "below --min-coverage 1.01" in (failure.get("message") or "")

    ungated = ElementTree.fromstring(quality_junit("r\x00", "standard", result))
    assert ungated.get("failures") == "0"


def test_quality_junit_option_writes_the_report_even_when_the_gate_fails(tmp_path: Path) -> None:
    from xml.etree import ElementTree

    out = tmp_path / "nested" / "quality.xml"
    repo = str(FIXTURES / "go-cli")
    args = ["quality", repo, "--no-cache", "--top", "200", "--junit", str(out)]
    ok = CliRunner().invoke(app, args)
    assert ok.exit_code == 0, ok.output
    assert ElementTree.parse(out).getroot().get("failures") == "0"
    failing = CliRunner().invoke(app, [*args, "--min-coverage", "1"])
    assert failing.exit_code == 1
    assert ElementTree.parse(out).getroot().get("failures") == "1"


def test_quality_junit_reports_an_unwritable_file(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x", encoding="utf-8")
    result = CliRunner().invoke(
        app,
        ["quality", str(FIXTURES / "go-cli"), "--no-cache", "--junit", str(blocked / "q.xml")],
    )
    assert result.exit_code == 2
    assert "cannot write" in result.output


def test_quality_sarif_has_one_error_per_unmet_gate(fastapi: Analysis) -> None:
    result = measure_tour(_tour(fastapi), fastapi.ranking, fastapi.entries)
    clean = quality_sarif("repo", result, 0.0)
    assert clean["version"] == "2.1.0"
    assert clean["runs"][0]["results"] == []
    assert clean["runs"][0]["tool"]["driver"]["name"] == "codetour"

    failing = quality_sarif("my/repo", result, 1.01, 1.01, 1.01)
    found = failing["runs"][0]["results"]
    rule_ids = {rule["id"] for rule in failing["runs"][0]["tool"]["driver"]["rules"]}
    assert found[0]["ruleId"] == "low-coverage"
    assert all(r["level"] == "error" and r["ruleId"] in rule_ids for r in found)
    assert "my/repo: importance coverage" in found[0]["message"]["text"]


def test_quality_sarif_reports_regressions_against_a_baseline() -> None:
    before = _quality(importance_coverage=0.9)
    now = _quality(importance_coverage=0.5)
    found = quality_sarif("r", now, baseline=before)["runs"][0]["results"]
    assert [r["ruleId"] for r in found] == ["importance-regression"]


def test_quality_sarif_option_writes_the_log_even_when_the_gate_fails(tmp_path: Path) -> None:
    out = tmp_path / "nested" / "quality.sarif"
    args = ["quality", str(FIXTURES / "go-cli"), "--no-cache", "--top", "200", "--sarif", str(out)]
    ok = CliRunner().invoke(app, args)
    assert ok.exit_code == 0, ok.output
    assert json.loads(out.read_text(encoding="utf-8"))["runs"][0]["results"] == []
    failing = CliRunner().invoke(app, [*args, "--min-coverage", "1"])
    assert failing.exit_code == 1
    results = json.loads(out.read_text(encoding="utf-8"))["runs"][0]["results"]
    assert [r["ruleId"] for r in results] == ["low-coverage"]


def test_quality_sarif_reports_an_unwritable_file(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x", encoding="utf-8")
    result = CliRunner().invoke(
        app,
        ["quality", str(FIXTURES / "go-cli"), "--no-cache", "--sarif", str(blocked / "q.sarif")],
    )
    assert result.exit_code == 2
    assert "cannot write" in result.output


def _quality(**changes: object) -> TourQuality:
    base = {
        "stops": 10,
        "chapters": 3,
        "top": 10,
        "symbols_toured": 8,
        "symbol_coverage": 0.8,
        "importance_coverage": 0.9,
        "files_considered": 5,
        "files_toured": 4,
        "file_coverage": 0.8,
        "entry_points": 4,
        "entry_points_toured": 1,
        "entry_coverage": 0.25,
        "chapter_balance": 0.5,
        "largest_chapter_share": 0.6,
        "narrated_by_model": 0.0,
        "missed": (),
    }
    return TourQuality.model_validate({**base, **changes})


def test_gate_failures_report_every_unmet_gate() -> None:
    from codetour.plan import gate_failures

    q = _quality()
    assert gate_failures(q) == []
    assert gate_failures(q, 0.9, 0.25, 0.5) == []
    kinds = [kind for kind, _ in gate_failures(q, 0.95, 0.5, 0.75)]
    assert kinds == ["low-coverage", "low-entry-coverage", "unbalanced"]
    messages = [m for _, m in gate_failures(q, None, 0.5, 0.75)]
    assert messages == [
        "entry point coverage 0.25 is below --min-entry-coverage 0.50",
        "chapter balance 0.50 is below --min-balance 0.75",
    ]


def test_entry_gate_does_not_apply_without_entry_points() -> None:
    from codetour.plan import gate_failures

    q = _quality(entry_points=0, entry_points_toured=0, entry_coverage=None)
    assert gate_failures(q, None, 1.0, None) == []


def test_junit_and_markdown_carry_the_extra_gates() -> None:
    q = _quality()
    xml = quality_junit("repo", "standard", q, None, 0.5, 0.75)
    assert xml.count("<failure ") == 2
    assert 'failures="1"' in xml
    assert 'type="low-entry-coverage"' in xml
    assert 'type="unbalanced"' in xml
    assert 'failures="0"' in quality_junit("repo", "standard", q, None, 0.1, 0.1)
    md = quality_markdown("repo", "standard", q, None, 0.5, 0.75)
    assert "Further gates failed" in md
    assert "--min-entry-coverage 0.50" in md
    assert "Further gates passed" in quality_markdown("repo", "standard", q, None, 0.1, 0.1)
    assert "Further gates" not in quality_markdown("repo", "standard", q)


def test_quality_command_gates_on_entry_coverage_and_balance(tmp_path: Path) -> None:
    runner = CliRunner()
    repo = str(FIXTURES / "go-cli")
    ok = runner.invoke(
        app, ["quality", repo, "--no-cache", "--min-entry-coverage", "0", "--min-balance", "0"]
    )
    assert ok.exit_code == 0, ok.output
    junit = tmp_path / "q.xml"
    bad = runner.invoke(
        app, ["quality", repo, "--no-cache", "--min-balance", "1", "--junit", str(junit)]
    )
    parsed = TourQuality.model_validate(
        json.loads(runner.invoke(app, ["quality", repo, "--no-cache", "--json"]).output)
    )
    if parsed.chapter_balance < 1:
        assert bad.exit_code == 1
        assert "below --min-balance 1.00" in bad.output
        assert 'type="unbalanced"' in junit.read_text(encoding="utf-8")
    low = runner.invoke(app, ["quality", repo, "--no-cache", "--min-entry-coverage", "2"])
    assert low.exit_code != 0  # out of range is a usage error


def test_baseline_flags_every_metric_that_fell_beyond_the_tolerance() -> None:
    from codetour.plan import gate_failures

    before = _quality(importance_coverage=0.9, entry_coverage=0.5, chapter_balance=0.9)
    assert gate_failures(before, baseline=before) == []
    improved = _quality(importance_coverage=0.95, entry_coverage=0.75, chapter_balance=0.95)
    assert gate_failures(improved, baseline=before) == []  # an improvement is never a failure
    worse = _quality(importance_coverage=0.7, entry_coverage=0.25, chapter_balance=0.9)
    failures = gate_failures(worse, baseline=before)
    assert [kind for kind, _ in failures] == [
        "importance-regression",
        "entry-regression",
    ]
    assert failures[0][1] == "importance coverage fell from 0.90 to 0.70 against the baseline"
    edge = _quality(importance_coverage=0.88, entry_coverage=0.5, chapter_balance=0.9)
    assert gate_failures(edge, baseline=before) == []  # exactly the tolerance is allowed
    assert gate_failures(edge, baseline=before, tolerance=0.0) != []


def test_baseline_skips_entry_coverage_when_either_side_has_no_entry_point() -> None:
    from codetour.plan import gate_failures

    some = _quality(entry_coverage=0.5)
    none = _quality(entry_coverage=None, entry_points=0, entry_points_toured=0)
    assert gate_failures(none, baseline=some) == []
    assert gate_failures(some, baseline=none) == []


def test_quality_command_gates_against_a_saved_baseline(tmp_path: Path) -> None:
    runner = CliRunner()
    repo = str(FIXTURES / "go-cli")
    saved = runner.invoke(app, ["quality", repo, "--no-cache", "--json"])
    baseline = tmp_path / "baseline.json"
    baseline.write_text(saved.output, encoding="utf-8")
    same = runner.invoke(app, ["quality", repo, "--no-cache", "--baseline", str(baseline)])
    assert same.exit_code == 0, same.output
    # A baseline that was better than anything reachable makes the run fail.
    data = json.loads(saved.output)
    assert data["importance_coverage"] < 0.95  # the fixture leaves room to claim a better baseline
    data.update(importance_coverage=1.0, symbol_coverage=1.0)
    baseline.write_text(json.dumps(data), encoding="utf-8")
    junit = tmp_path / "q.xml"
    worse = runner.invoke(
        app, ["quality", repo, "--no-cache", "--baseline", str(baseline), "--junit", str(junit)]
    )
    assert worse.exit_code == 1
    assert "against the baseline" in worse.output
    assert "-regression" in junit.read_text(encoding="utf-8")
    loose = runner.invoke(
        app, ["quality", repo, "--no-cache", "--baseline", str(baseline), "--tolerance", "1"]
    )
    assert loose.exit_code == 0, loose.output


def test_quality_baseline_must_be_a_readable_quality_report(tmp_path: Path) -> None:
    runner = CliRunner()
    repo = str(FIXTURES / "go-cli")
    missing = runner.invoke(app, ["quality", repo, "--baseline", str(tmp_path / "none.json")])
    assert missing.exit_code == 2
    assert "cannot read" in missing.output
    junk = tmp_path / "junk.json"
    junk.write_text("{}", encoding="utf-8")
    bad = runner.invoke(app, ["quality", repo, "--baseline", str(junk)])
    assert bad.exit_code == 2
    assert "is not a `codetour quality --json` report" in bad.output


def test_quality_annotation_escapes_and_names_the_gate() -> None:
    line = quality_annotation("low-coverage", "50% low\nsecond")
    assert line == "::error title=Tour quality%3A low-coverage::50%25 low%0Asecond"


def test_quality_command_github_prints_annotations_for_unmet_gates() -> None:
    runner = CliRunner()
    repo = str(FIXTURES / "go-cli")
    bad = runner.invoke(app, ["quality", repo, "--no-cache", "--min-coverage", "1.0", "--github"])
    ok = runner.invoke(app, ["quality", repo, "--no-cache", "--min-coverage", "0", "--github"])
    assert ok.exit_code == 0
    assert "::error" not in ok.output
    assert bad.exit_code == 1
    assert "::error title=Tour quality%3A low-coverage::importance coverage" in bad.output
    both = runner.invoke(app, ["quality", repo, "--no-cache", "--json", "--github"])
    assert both.exit_code == 2


def test_file_coverage_gate_reports_a_low_share_of_touched_files() -> None:
    from codetour.plan import gate_failures

    q = _quality(files_considered=10, files_toured=4, file_coverage=0.4)
    assert gate_failures(q, min_file_coverage=0.4) == []
    assert gate_failures(q, min_file_coverage=0.5) == [
        ("low-file-coverage", "file coverage 0.40 is below --min-file-coverage 0.50")
    ]
    xml = quality_junit("repo", "standard", q, min_file_coverage=0.5)
    assert 'type="low-file-coverage"' in xml
    assert "Further gates failed" in quality_markdown("repo", "standard", q, min_file_coverage=0.5)
    assert "Further gates passed" in quality_markdown("repo", "standard", q, min_file_coverage=0.1)
    results = quality_sarif("repo", q, min_file_coverage=0.5)["runs"][0]["results"]
    assert [r["ruleId"] for r in results] == ["low-file-coverage"]


def test_quality_command_gates_on_file_coverage() -> None:
    runner = CliRunner()
    repo = str(FIXTURES / "go-cli")
    ok = runner.invoke(app, ["quality", repo, "--no-cache", "--min-file-coverage", "0"])
    assert ok.exit_code == 0, ok.output
    bad = runner.invoke(
        app, ["quality", repo, "--no-cache", "--min-file-coverage", "1.0", "--github"]
    )
    parsed = TourQuality.model_validate(
        json.loads(runner.invoke(app, ["quality", repo, "--no-cache", "--json"]).output)
    )
    if parsed.file_coverage < 1:
        assert bad.exit_code == 1
        assert "title=Tour quality%3A low-file-coverage" in bad.output
    assert runner.invoke(app, ["quality", repo, "--min-file-coverage", "2"]).exit_code != 0
