from __future__ import annotations

import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from codetour.cli import app
from codetour.export import SiteNotFoundError, make_server


@pytest.fixture
def base_url(tmp_path: Path) -> Iterator[str]:
    (tmp_path / "index.html").write_text("<h1>tour</h1>", encoding="utf-8")
    (tmp_path / ".tours").mkdir()
    (tmp_path / ".tours" / "overview.tour").write_text("{}", encoding="utf-8")
    server = make_server(tmp_path, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_serves_index_and_dotfiles(base_url: str) -> None:
    with urllib.request.urlopen(base_url + "/") as response:
        assert b"<h1>tour</h1>" in response.read()
    with urllib.request.urlopen(base_url + "/.tours/overview.tour") as response:
        assert response.status == 200


def test_missing_file_is_404(base_url: str) -> None:
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(base_url + "/nope.html")
    assert caught.value.code == 404


def test_does_not_escape_root(base_url: str) -> None:
    request = urllib.request.Request(base_url + "/../../etc/passwd")
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(request)


def test_requires_built_site(tmp_path: Path) -> None:
    with pytest.raises(SiteNotFoundError):
        make_server(tmp_path, port=0)


def test_serve_command_reports_missing_site(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["serve", str(tmp_path)])
    assert result.exit_code == 2
    assert "codetour build" in result.output
