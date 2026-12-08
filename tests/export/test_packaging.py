from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from codetour.export import find_viewer_assets, make_bundle, write_site
from codetour.pipeline import analyse, tell_tour

ROOT = Path(__file__).resolve().parents[2]
VIEWER_DIST = ROOT / "viewer" / "dist"

needs_viewer = pytest.mark.skipif(
    not (VIEWER_DIST / "index.html").is_file(),
    reason="the viewer is not built (run `pnpm build` in viewer/)",
)
needs_uv = pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> zipfile.ZipFile:
    out = tmp_path_factory.mktemp("wheel")
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(out), str(ROOT)],
        check=True,
        capture_output=True,
        text=True,
    )
    (path,) = out.glob("codetour_gen-*.whl")
    return zipfile.ZipFile(path)


@pytest.mark.packaging
@needs_viewer
@needs_uv
class TestWheel:
    def test_contains_the_built_viewer_beside_the_engine(self, wheel: zipfile.ZipFile) -> None:
        names = set(wheel.namelist())
        assert "codetour/site_assets/index.html" in names
        assert any(
            n.startswith("codetour/site_assets/assets/") and n.endswith(".js") for n in names
        )
        assert "codetour/cli.py" in names

    def test_keeps_the_data_placeholder_the_builder_replaces(self, wheel: zipfile.ZipFile) -> None:
        html = wheel.read("codetour/site_assets/index.html").decode()
        assert html.count('id="codetour-data"') == 1

    def test_leaves_out_sources_and_test_fixtures(self, wheel: zipfile.ZipFile) -> None:
        names = wheel.namelist()
        assert not any(n.startswith(("tests/", "viewer/")) for n in names)
        assert not any(n.endswith((".tsx", ".ts.map")) for n in names)


@needs_viewer
def test_bundled_assets_are_found_without_configuration_in_a_source_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CODETOUR_VIEWER_DIST", raising=False)
    assert (find_viewer_assets() / "index.html").is_file()
    root = ROOT / "tests" / "fixtures" / "repos" / "go-cli"
    tour, _ = tell_tour(analyse(root, use_git=False))
    bundle, _ = make_bundle(tour, root)
    index = write_site(bundle, tmp_path / "site")
    assert "go-cli" in index.read_text(encoding="utf-8")
