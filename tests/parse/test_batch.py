from __future__ import annotations

import time
from pathlib import Path

import pytest

from codetour.parse import parse_repo
from codetour.parse.batch import SERIAL_THRESHOLD
from codetour.scan import SourceFile, scan_repo
from codetour.scan.languages import Language

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "repos"


def _make_repo(root: Path, count: int) -> None:
    for i in range(count):
        if i % 2:
            (root / f"mod{i}.py").write_text(
                f"import os\n\nclass C{i}:\n    def run(self):\n        return helper{i}()\n\n"
                f"def helper{i}():\n    return os.getcwd()\n",
                encoding="utf-8",
            )
        else:
            (root / f"mod{i}.ts").write_text(
                f"import {{ x }} from './mod{i + 1}';\n"
                f"export class C{i} {{ run() {{ return x(); }} }}\n",
                encoding="utf-8",
            )


def test_parallel_and_serial_parsing_agree_and_keep_input_order(tmp_path: Path) -> None:
    _make_repo(tmp_path, SERIAL_THRESHOLD * 2)
    files = scan_repo(tmp_path).files
    serial = parse_repo(tmp_path, files, workers=1)
    parallel = parse_repo(tmp_path, files, workers=3)
    assert [p.path for p in parallel.parses] == [f.path for f in files]
    assert parallel.parses == serial.parses
    assert not parallel.failures


def test_fixture_repositories_parse_without_failures() -> None:
    for repo in sorted(p for p in FIXTURES.iterdir() if p.is_dir()):
        files = scan_repo(repo).files
        outcome = parse_repo(repo, files, workers=1)
        assert not outcome.failures, repo.name
        assert len(outcome.parses) == len(files)
        assert outcome.symbol_count > 0, repo.name


def test_cache_is_used_on_the_second_run(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _make_repo(repo, SERIAL_THRESHOLD + 6)
    files = scan_repo(repo).files
    cache = tmp_path / "cache"

    first = parse_repo(repo, files, cache_dir=cache, workers=2)
    assert (first.cache_hits, first.cache_misses) == (0, len(files))

    second = parse_repo(repo, files, cache_dir=cache, workers=2)
    assert (second.cache_hits, second.cache_misses) == (len(files), 0)
    assert second.parses == first.parses


def test_without_a_cache_directory_nothing_is_counted(tmp_path: Path) -> None:
    _make_repo(tmp_path, 4)
    outcome = parse_repo(tmp_path, scan_repo(tmp_path).files, workers=1)
    assert (outcome.cache_hits, outcome.cache_misses) == (0, 0)


def test_unreadable_file_is_reported_and_the_rest_still_parse(tmp_path: Path) -> None:
    (tmp_path / "ok.py").write_text("def f():\n    pass\n", encoding="utf-8")
    ghost = SourceFile(path="gone.py", language=Language.PYTHON, size=1, sha256="0" * 64)
    files = [*scan_repo(tmp_path).files, ghost]
    outcome = parse_repo(tmp_path, files, workers=1)
    assert [p.path for p in outcome.parses] == ["ok.py"]
    assert [f.path for f in outcome.failures] == ["gone.py"]
    assert "cannot read file" in outcome.failures[0].message


def test_invalid_utf8_source_still_parses(tmp_path: Path) -> None:
    (tmp_path / "latin.py").write_bytes(b"# caf\xe9\ndef f():\n    pass\n")
    outcome = parse_repo(tmp_path, scan_repo(tmp_path).files, workers=1)
    assert not outcome.failures
    assert [s.name for s in outcome.parses[0].symbols] == ["f"]


def test_totals_add_up(tmp_path: Path) -> None:
    _make_repo(tmp_path, 6)
    outcome = parse_repo(tmp_path, scan_repo(tmp_path).files, workers=1)
    assert outcome.symbol_count == sum(len(p.symbols) for p in outcome.parses)
    assert outcome.reference_count > 0


@pytest.mark.slow
def test_two_thousand_files_parse_in_under_ten_seconds(tmp_path: Path) -> None:
    _make_repo(tmp_path, 2000)
    files = scan_repo(tmp_path).files
    assert len(files) == 2000
    started = time.perf_counter()
    outcome = parse_repo(tmp_path, files)
    elapsed = time.perf_counter() - started
    assert len(outcome.parses) == 2000
    assert elapsed < 10, f"took {elapsed:.1f}s"
