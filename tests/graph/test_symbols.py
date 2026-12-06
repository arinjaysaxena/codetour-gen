from __future__ import annotations

from codetour.graph import SymbolTable, symbol_id

from .conftest import MakeRepo


def test_indexes_definitions_by_file_name_and_id(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {
            "a.py": "class Repo:\n    def save(self): ...\n\ndef helper(): ...\n",
            "b.py": "def helper(): ...\n",
        }
    )
    table = repo.table
    assert isinstance(table, SymbolTable)
    assert table.files() == ["a.py", "b.py"]
    assert len(table) == 4
    assert [s.qualified_name for s in table.in_file("a.py")] == ["Repo", "Repo.save", "helper"]
    assert table.lookup("a.py", "Repo.save") is not None
    assert table.lookup("a.py", "Repo.nope") is None
    assert {e.path for e in table.named("helper")} == {"a.py", "b.py"}
    entry = table.get(symbol_id("a.py", "Repo"))
    assert entry is not None
    assert entry.id == "a.py::Repo"


def test_top_level_ignores_nested_members(make_repo: MakeRepo) -> None:
    repo = make_repo({"a.py": "class Repo:\n    def save(self): ...\n"})
    assert repo.table.top_level("a.py", "Repo") is not None
    assert repo.table.top_level("a.py", "save") is None
    assert repo.table.top_level("missing.py", "Repo") is None
