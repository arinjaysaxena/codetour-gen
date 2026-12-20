"""Files that should never be toured: tests, generated code and vendored dependencies."""

from __future__ import annotations

import posixpath
import re

_TEST_DIRS = frozenset(
    {"test", "tests", "__tests__", "spec", "specs", "e2e", "testdata", "fixtures", "t", "xt"}
)
_VENDOR_DIRS = frozenset(
    {
        "vendor",
        "third_party",
        "third-party",
        "node_modules",
        "site-packages",
        "bower_components",
        "_build",
        "_opam",
        "blib",
        "extlib",
    }
)
_GENERATED_DIRS = frozenset({"generated", "__generated__", "gen", "autogen"})

_TEST_NAME = re.compile(
    r"""(?:^test_.+\.py$|^.+_test\.(?:py|go|rs|lua|jl|ml)$|^test_.+\.ml$|^.+_spec\.(?:lua|rb|exs)$|^conftest\.py$
        |^.+\.(?:test|spec)\.[cm]?[jt]sx?$|^.+(?:Test|Tests|IT)\.(?:java|kt|cs|php|fs|fsx)$|^(?:.+(?:Spec|Test|Tests)|Spec)\.hs$|^runtests\.jl$|^.+\.t$|^test_.+\.(?:sh|bash)$|^.+_test\.(?:sh|bash)$)""",
    re.VERBOSE,
)
_GENERATED_NAME = re.compile(
    r"""(?:\.pb\.go$|_pb2(?:_grpc)?\.pyi?$|\.generated\.\w+$|_generated\.\w+$
        |\.gen\.go$|\.g\.cs$|\.Designer\.cs$|\.g\.dart$|\.min\.[cm]?js$)""",
    re.VERBOSE,
)
_GENERATED_MARKER = re.compile(
    r"(?:Code generated .* DO NOT EDIT|@generated\b|DO NOT EDIT|auto-?generated)", re.IGNORECASE
)
_MARKER_LINES = 5


def exclusion_reason(path: str, text: str | None = None) -> str | None:
    """Why a file is left out of ranking and tours: test, generated or vendored (else None)."""
    parts = path.replace("\\", "/").split("/")
    name = parts[-1]
    directories = {p.lower() for p in parts[:-1]}
    if directories & _VENDOR_DIRS:
        return "vendored"
    if directories & _TEST_DIRS or _TEST_NAME.match(name):
        return "test"
    if directories & _GENERATED_DIRS or _GENERATED_NAME.search(name):
        return "generated"
    if text is not None:
        head = "\n".join(text.splitlines()[:_MARKER_LINES])
        if _GENERATED_MARKER.search(head):
            return "generated"
    return None


def is_excluded(path: str, text: str | None = None) -> bool:
    return exclusion_reason(path, text) is not None


def stem(path: str) -> str:
    return posixpath.splitext(posixpath.basename(path))[0]
