from __future__ import annotations

from codetour.graph import Confidence, EdgeKind
from codetour.graph.models import ResolveStatus

from .conftest import MakeRepo
from .test_build import graph_of, link

FILES = {
    "bin/run.sh": (
        'source "$(dirname "$0")/../lib/log.sh"\n'
        ". ./local.sh\n"
        "source lib/util.sh\n"
        'source "$ROOT/lib/util.sh"\n'
        "source lib/missing.sh\n"
        'source "$ROOT/lib/gone.sh"\n'
        'source "$file"\n'
        "source /etc/profile\n"
        "main() { log_info; fmt_name; shout; }\n"
    ),
    "bin/local.sh": "shout() { echo hi; }\n",
    "lib/log.sh": "log_info() { echo hi; }\n",
    "lib/util.sh": "fmt_name() { echo hi; }\n",
}


def test_a_literal_path_is_looked_for_beside_the_script_then_at_the_root(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(FILES)
    assert repo.of("bin/run.sh", "./local.sh").targets == ("bin/local.sh",)
    assert repo.of("bin/run.sh", "lib/util.sh").targets == ("lib/util.sh",)
    assert repo.of("bin/run.sh", "lib/util.sh").confidence is Confidence.HIGH


def test_a_computed_path_resolves_by_its_literal_tail(make_repo: MakeRepo) -> None:
    repo = make_repo(FILES)
    assert repo.of("bin/run.sh", "$/../lib/log.sh").targets == ("lib/log.sh",)
    assert repo.of("bin/run.sh", "$/lib/util.sh").targets == ("lib/util.sh",)


def test_a_tail_found_only_in_a_sub_project_is_medium_confidence(make_repo: MakeRepo) -> None:
    repo = make_repo({"run.sh": 'source "$HERE/common.sh"\n', "tools/common.sh": "f() { :; }\n"})
    r = repo.of("run.sh", "$/common.sh")
    assert r.targets == ("tools/common.sh",)
    assert r.confidence is Confidence.MEDIUM


def test_what_cannot_be_found_is_unresolved_or_external(make_repo: MakeRepo) -> None:
    repo = make_repo(FILES)
    assert repo.of("bin/run.sh", "lib/missing.sh").status is ResolveStatus.UNRESOLVED
    assert repo.of("bin/run.sh", "$/lib/gone.sh").status is ResolveStatus.EXTERNAL
    assert repo.of("bin/run.sh", "/etc/profile").status is ResolveStatus.EXTERNAL


def test_a_script_never_sources_itself(make_repo: MakeRepo) -> None:
    repo = make_repo({"a.sh": "source ./a.sh\n"})
    assert repo.of("a.sh", "./a.sh").status is ResolveStatus.UNRESOLVED


def test_functions_of_sourced_files_are_called_by_their_plain_names(make_repo: MakeRepo) -> None:
    g = graph_of(make_repo, FILES)
    for callee, file in (("log_info", "lib/log.sh"), ("fmt_name", "lib/util.sh")):
        assert link(g, EdgeKind.CALL, "bin/run.sh::main", f"{file}::{callee}") is not None
    assert link(g, EdgeKind.CALL, "bin/run.sh::main", "bin/local.sh::shout") is not None
