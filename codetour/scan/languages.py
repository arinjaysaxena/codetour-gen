"""Map file names to the languages the engine can analyse."""

from __future__ import annotations

from enum import StrEnum
from pathlib import PurePosixPath


class Language(StrEnum):
    TYPESCRIPT = "typescript"
    JAVASCRIPT = "javascript"
    PYTHON = "python"
    JAVA = "java"
    GO = "go"
    RUST = "rust"
    CSHARP = "csharp"
    KOTLIN = "kotlin"
    PHP = "php"
    RUBY = "ruby"
    SWIFT = "swift"
    CPP = "cpp"
    SCALA = "scala"
    ELIXIR = "elixir"
    LUA = "lua"
    DART = "dart"
    ZIG = "zig"
    HASKELL = "haskell"
    JULIA = "julia"
    OCAML = "ocaml"
    PERL = "perl"
    BASH = "bash"
    FSHARP = "fsharp"


_EXTENSIONS: dict[str, Language] = {
    ".ts": Language.TYPESCRIPT,
    ".tsx": Language.TYPESCRIPT,
    ".mts": Language.TYPESCRIPT,
    ".cts": Language.TYPESCRIPT,
    ".js": Language.JAVASCRIPT,
    ".jsx": Language.JAVASCRIPT,
    ".mjs": Language.JAVASCRIPT,
    ".cjs": Language.JAVASCRIPT,
    ".py": Language.PYTHON,
    ".pyi": Language.PYTHON,
    ".java": Language.JAVA,
    ".go": Language.GO,
    ".rs": Language.RUST,
    ".cs": Language.CSHARP,
    ".kt": Language.KOTLIN,
    ".php": Language.PHP,
    ".rb": Language.RUBY,
    ".swift": Language.SWIFT,
    ".scala": Language.SCALA,
    ".ex": Language.ELIXIR,
    ".exs": Language.ELIXIR,
    ".lua": Language.LUA,
    ".dart": Language.DART,
    ".zig": Language.ZIG,
    ".hs": Language.HASKELL,
    ".jl": Language.JULIA,
    ".ml": Language.OCAML,
    ".pl": Language.PERL,
    ".pm": Language.PERL,
    ".t": Language.PERL,
    ".psgi": Language.PERL,
    ".sh": Language.BASH,
    ".bash": Language.BASH,
    ".fs": Language.FSHARP,
    ".fsx": Language.FSHARP,
    # C and C++ share one grammar: tree-sitter-cpp parses C, and ``.h`` cannot tell them apart.
    ".c": Language.CPP,
    ".h": Language.CPP,
    ".cc": Language.CPP,
    ".cpp": Language.CPP,
    ".cxx": Language.CPP,
    ".hh": Language.CPP,
    ".hpp": Language.CPP,
    ".hxx": Language.CPP,
}

# Machine-written or minified output that is never worth touring.
_SKIPPED_SUFFIXES = (".min.js", ".min.mjs", ".bundle.js", ".d.ts", ".d.mts", ".d.cts")


def detect_language(path: str) -> Language | None:
    """Return the language for a file name or path, or None when it is not supported."""
    name = PurePosixPath(path.replace("\\", "/")).name.lower()
    if name.endswith(_SKIPPED_SUFFIXES):
        return None
    return _EXTENSIONS.get(PurePosixPath(name).suffix)
