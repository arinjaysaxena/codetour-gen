from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.export import (
    TourBundle,
    ViewerNotBuiltError,
    collect_sources,
    find_viewer_assets,
    inject_bundle,
    make_bundle,
    write_site,
)
from codetour.pipeline import analyse, tell_tour

FIXTURES = Path(__file__).parent.parent / "fixtures" / "repos"
TEMPLATE = (
    '<!doctype html><html><body><div id="root"></div>\n'
    '<script id="codetour-data" type="application/json">null</script>\n'
    '<script type="module" src="./assets/app.js"></script></body></html>'
)


@pytest.fixture(scope="module")
def fastapi_bundle() -> TourBundle:
    root = FIXTURES / "fastapi-service"
    tour, _ = tell_tour(analyse(root, use_git=False))
    bundle, collected = make_bundle(tour, root)
    assert collected.skipped == []
    return bundle


@pytest.fixture
def viewer_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(TEMPLATE, encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('viewer')", encoding="utf-8")
    return dist


def _embedded(html: str) -> dict[str, object]:
    match = re.search(
        r'<script id="codetour-data" type="application/json">(.*?)</script>', html, re.S
    )
    assert match
    data = json.loads(match.group(1))
    assert isinstance(data, dict)
    return data


def test_bundle_holds_the_source_of_every_stop_file(fastapi_bundle: TourBundle) -> None:
    paths = {stop.path for stop in fastapi_bundle.tour.stops}
    assert set(fastapi_bundle.sources) == paths
    assert "class OrderService" in fastapi_bundle.sources["app/services/order_service.py"]


def test_collect_sources_refuses_symlinks_that_leave_the_repository(
    fastapi_bundle: TourBundle, tmp_path: Path
) -> None:
    outside = tmp_path / "secret.txt"
    outside.write_text("top secret", encoding="utf-8")
    repo = tmp_path / "repo"
    (repo / "app" / "services").mkdir(parents=True)
    link = repo / "app" / "services" / "order_service.py"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlinks unavailable")
    result = collect_sources(fastapi_bundle.tour, repo)
    assert "app/services/order_service.py" not in result.sources
    assert ("app/services/order_service.py", "outside the repository") in result.skipped
    assert "top secret" not in json.dumps(result.sources)


def test_collect_sources_reports_missing_and_oversized_files(
    fastapi_bundle: TourBundle, tmp_path: Path
) -> None:
    repo = tmp_path / "repo"
    (repo / "app").mkdir(parents=True)
    (repo / "app" / "models.py").write_text("x" * 100, encoding="utf-8")
    result = collect_sources(fastapi_bundle.tour, repo, max_file_bytes=50)
    reasons = dict(result.skipped)
    assert reasons["app/models.py"] == "larger than 50 bytes"
    assert reasons["app/db.py"] == "not a file"
    assert result.sources == {}


def test_inject_bundle_survives_hostile_source_text(fastapi_bundle: TourBundle) -> None:
    hostile = TourBundle(
        tour=fastapi_bundle.tour,
        sources={
            "a.py": "</script><script>alert(1)</script> <!-- \\1 \\g<0> " + chr(0x2028) + ' "&"'
        },
    )
    html = inject_bundle(TEMPLATE, hostile)
    assert html.count("</script>") == TEMPLATE.count("</script>")
    assert "<script>alert" not in html
    assert _embedded(html)["sources"] == hostile.sources
    assert TourBundle.model_validate(_embedded(html)).tour == fastapi_bundle.tour


def test_inject_bundle_needs_exactly_one_data_element(fastapi_bundle: TourBundle) -> None:
    with pytest.raises(ViewerNotBuiltError, match="found 0"):
        inject_bundle("<html></html>", fastapi_bundle)
    with pytest.raises(ViewerNotBuiltError, match="found 2"):
        inject_bundle(TEMPLATE + TEMPLATE, fastapi_bundle)


def test_write_site_copies_assets_and_writes_data(
    fastapi_bundle: TourBundle, viewer_dist: Path, tmp_path: Path
) -> None:
    out = tmp_path / "site"
    index = write_site(fastapi_bundle, out, viewer_dist)
    assert index == out / "index.html"
    assert (out / "assets" / "app.js").read_text(encoding="utf-8") == "console.log('viewer')"
    assert json.loads((out / "tour.json").read_text(encoding="utf-8"))["repo"] == "fastapi-service"
    assert _embedded(index.read_text(encoding="utf-8"))["sources"]


def test_write_site_leaves_the_output_alone_when_the_viewer_is_broken(
    fastapi_bundle: TourBundle, tmp_path: Path
) -> None:
    broken = tmp_path / "dist"
    broken.mkdir()
    (broken / "index.html").write_text("<html></html>", encoding="utf-8")
    out = tmp_path / "site"
    with pytest.raises(ViewerNotBuiltError):
        write_site(fastapi_bundle, out, broken)
    assert not out.exists()


def test_find_viewer_assets_honours_the_environment(
    viewer_dist: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODETOUR_VIEWER_DIST", str(viewer_dist))
    assert find_viewer_assets() == viewer_dist
    monkeypatch.setenv("CODETOUR_VIEWER_DIST", str(tmp_path / "missing"))
    with pytest.raises(ViewerNotBuiltError, match="No built viewer"):
        find_viewer_assets()
    assert os.environ["CODETOUR_VIEWER_DIST"]


def test_build_command_writes_a_site(viewer_dist: Path, tmp_path: Path) -> None:
    out = tmp_path / "site"
    result = CliRunner().invoke(
        app,
        [
            "build",
            str(FIXTURES / "go-cli"),
            "-o",
            str(out),
            "--viewer",
            str(viewer_dist),
            "--no-cache",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "stops in" in result.output
    data = _embedded((out / "index.html").read_text(encoding="utf-8"))
    assert data["sources"]


def test_build_command_names_the_site_with_the_name_option(
    viewer_dist: Path, tmp_path: Path
) -> None:
    out = tmp_path / "site"
    result = CliRunner().invoke(
        app,
        [
            "build",
            str(FIXTURES / "go-cli"),
            "-o",
            str(out),
            "--viewer",
            str(viewer_dist),
            "--name",
            "Acme CLI",
            "--no-cache",
        ],
    )
    assert result.exit_code == 0, result.output
    data = _embedded((out / "index.html").read_text(encoding="utf-8"))
    tour = data["tour"]
    assert isinstance(tour, dict)
    assert tour["repo"] == "Acme CLI"


def test_build_command_explains_a_missing_viewer(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app,
        [
            "build",
            str(FIXTURES / "go-cli"),
            "-o",
            str(tmp_path / "s"),
            "--viewer",
            str(tmp_path),
            "--no-cache",
        ],
    )
    assert result.exit_code == 2
    assert "No built viewer" in result.output
