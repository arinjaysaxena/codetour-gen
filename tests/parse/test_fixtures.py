"""Parse every source file in the fixture repositories: no crashes, no syntax errors."""

from __future__ import annotations

from pathlib import Path

import pytest

from codetour.parse import FileParse, RefKind, parse_file
from codetour.scan.languages import detect_language

REPOS = Path(__file__).resolve().parent.parent / "fixtures" / "repos"


def _sources() -> list[Path]:
    return sorted(p for p in REPOS.rglob("*") if p.is_file() and detect_language(p.name))


def test_fixtures_contain_sources_in_every_supported_family() -> None:
    suffixes = {p.suffix for p in _sources()}
    assert {".py", ".ts", ".java", ".go", ".rs"} <= suffixes


@pytest.mark.parametrize("path", _sources(), ids=lambda p: str(p.relative_to(REPOS)))
def test_fixture_file_parses_cleanly(path: Path) -> None:
    language = detect_language(path.name)
    assert language is not None
    result = parse_file(path.name, path.read_bytes(), language)
    assert not result.has_syntax_errors
    if path.stat().st_size > 0:
        assert result.symbols or result.references, "non-empty files yield something"
    for symbol in result.symbols:
        assert 1 <= symbol.start_line <= symbol.end_line


def _parse(path: Path) -> FileParse:
    language = detect_language(path.name)
    assert language is not None
    return parse_file(path.name, path.read_bytes(), language)


def test_fastapi_routes_are_visible_as_decorators() -> None:
    decorators = [
        d
        for p in (REPOS / "fastapi-service").rglob("*.py")
        for s in _parse(p).symbols
        for d in s.decorators
    ]
    assert any(
        d.startswith(("router.get", "router.post", "app.get", "app.post")) for d in decorators
    )


def test_relative_imports_are_extracted_in_the_express_fixture() -> None:
    result = _parse(REPOS / "express-app" / "src" / "server.ts")
    modules = {r.module for r in result.references if r.kind is RefKind.IMPORT}
    assert any(m is not None and m.startswith(".") for m in modules)
