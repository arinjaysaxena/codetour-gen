from __future__ import annotations

from codetour.graph import Confidence, ResolveStatus

from .conftest import MakeRepo

FILES = {
    "app/__init__.py": "",
    "app/models.py": "class Order: ...\n",
    "app/db.py": (
        "from app.models import Order\nfrom . import models\nfrom .models import Order as O\n"
    ),
    "app/services/__init__.py": "from .order_service import place\n",
    "app/services/order_service.py": "def place(): ...\n",
    "app/main.py": (
        "from app.services import place\n"
        "from app import db\n"
        "from app.services.order_service import place as p2\n"
        "import app.models\n"
        "import fastapi\n"
        "from missing_pkg import x\n"
        "from app.nothing import y\n"
        "from app.models import CONSTANT\n"
        "from ..outside import z\n"
        "from app.models import *\n"
    ),
}


def test_absolute_from_import_binds_the_symbol(make_repo: MakeRepo) -> None:
    repo = make_repo({k: v for k, v in FILES.items()})
    r = repo.of("app/db.py", "Order", "app.models")
    assert (r.status, r.confidence, r.targets, r.symbol) == (
        ResolveStatus.RESOLVED,
        Confidence.HIGH,
        ("app/models.py",),
        "Order",
    )


def test_symbol_re_exported_by_an_init_module(make_repo: MakeRepo) -> None:
    repo = make_repo(dict(FILES))
    r = repo.of("app/main.py", "place", "app.services")
    # `place` is only imported (re-exported) in __init__, not defined there
    assert r.status is ResolveStatus.RESOLVED
    assert r.targets == ("app/services/__init__.py",)
    assert r.confidence is Confidence.MEDIUM


def test_from_package_import_submodule(make_repo: MakeRepo) -> None:
    repo = make_repo(dict(FILES))
    assert repo.of("app/main.py", "db").targets == ("app/db.py",)
    assert repo.of("app/db.py", "models", ".").targets == ("app/models.py",)


def test_relative_import_with_alias(make_repo: MakeRepo) -> None:
    repo = make_repo(dict(FILES))
    r = repo.of("app/db.py", "Order", ".models")
    assert r.targets == ("app/models.py",)
    assert r.symbol == "Order"


def test_plain_import_resolves_to_the_module_file(make_repo: MakeRepo) -> None:
    repo = make_repo(dict(FILES))
    r = repo.of("app/main.py", "app.models")
    assert r.status is ResolveStatus.RESOLVED
    assert r.targets == ("app/models.py",)
    assert r.symbol is None


def test_external_unresolved_and_wildcard(make_repo: MakeRepo) -> None:
    repo = make_repo(dict(FILES))
    assert repo.of("app/main.py", "fastapi").status is ResolveStatus.EXTERNAL
    assert repo.of("app/main.py", "x").status is ResolveStatus.EXTERNAL
    missing = repo.of("app/main.py", "y")
    assert missing.status is ResolveStatus.UNRESOLVED
    assert missing.confidence is Confidence.LOW
    escaped = repo.of("app/main.py", "z")
    assert escaped.status is ResolveStatus.UNRESOLVED
    star = repo.of("app/main.py", "*")
    assert star.targets == ("app/models.py",)
    assert star.symbol is None


def test_name_missing_from_an_existing_module_is_medium_confidence(make_repo: MakeRepo) -> None:
    repo = make_repo(dict(FILES))
    r = repo.of("app/main.py", "CONSTANT")
    assert r.status is ResolveStatus.RESOLVED
    assert r.confidence is Confidence.MEDIUM
    assert r.targets == ("app/models.py",)
    assert r.note is not None


def test_src_layout_is_a_source_root(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {
            "src/pkg/__init__.py": "",
            "src/pkg/core.py": "def run(): ...\n",
            "tests/t.py": "from pkg.core import run\n",
        }
    )
    r = repo.of("tests/t.py", "run")
    assert r.targets == ("src/pkg/core.py",)
    assert r.symbol == "run"
