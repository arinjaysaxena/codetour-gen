import pytest

from codetour.scan import Language, detect_language


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/app.ts", Language.TYPESCRIPT),
        ("ui/App.TSX", Language.TYPESCRIPT),
        ("lib/index.mjs", Language.JAVASCRIPT),
        ("pkg/mod.py", Language.PYTHON),
        ("a/B.java", Language.JAVA),
        ("cmd/main.go", Language.GO),
        ("src/lib.rs", Language.RUST),
        ("src/Program.cs", Language.CSHARP),
        ("src/Main.kt", Language.KOTLIN),
        ("src/main/scala/Main.scala", Language.SCALA),
        ("app/Order.php", Language.PHP),
        ("src/Order.fs", Language.FSHARP),
        ("scripts/build.fsx", Language.FSHARP),
        ("win\\style\\path.py", Language.PYTHON),
    ],
)
def test_detects_supported_languages(path: str, expected: Language) -> None:
    assert detect_language(path) is expected


@pytest.mark.parametrize(
    "path", ["README.md", "Makefile", "x.min.js", "types/index.d.ts", "noext", "a.json"]
)
def test_ignores_unsupported_minified_and_declaration_files(path: str) -> None:
    assert detect_language(path) is None
