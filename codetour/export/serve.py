"""Serve a built tour site from a local directory."""

from __future__ import annotations

import functools
import http.server
from pathlib import Path


class SiteNotFoundError(Exception):
    """The directory does not contain a built tour site."""


def make_server(
    directory: Path, host: str = "127.0.0.1", port: int = 8000
) -> http.server.HTTPServer:
    """Create (but do not start) a static file server rooted at ``directory``.

    Port 0 picks a free port; read it back from ``server.server_address``.
    """
    if not (directory / "index.html").is_file():
        raise SiteNotFoundError(f"{directory} has no index.html; run `codetour build` first")
    handler = functools.partial(_QuietHandler, directory=str(directory))
    return http.server.ThreadingHTTPServer((host, port), handler)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return
