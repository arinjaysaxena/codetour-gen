from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/lib/util.sh"
. ./lib/log.sh
source lib/a.sh
source "$ROOT_DIR"/lib/b.sh
source "$config_file"
source ~/.profile

log_info() { echo hi; }
_private() { :; }
function build {
  fmt_name "$1" | tr a b
  git status
}
main() { build; local x; }
main "$@"
[[ -n $x ]] && cleanup
"""


def test_functions_are_defined_in_both_syntaxes_and_underscore_is_private(bash: Parse) -> None:
    result = bash(SOURCE)
    assert symbol(result, "log_info").kind is SymbolKind.FUNCTION
    assert symbol(result, "build").exported
    assert symbol(result, "main").exported
    assert not symbol(result, "_private").exported


def test_source_and_dot_import_the_first_argument(bash: Parse) -> None:
    imports = {r.module for r in refs(bash(SOURCE), RefKind.IMPORT)}
    assert imports == {"$/lib/util.sh", "./lib/log.sh", "lib/a.sh", "$/lib/b.sh", "~/.profile"}


def test_a_path_with_nothing_literal_is_no_import(bash: Parse) -> None:
    assert refs(bash('source "$file"\nsource "${DIR}/"\n'), RefKind.IMPORT) == []


def test_nested_substitutions_leave_the_literal_tail(bash: Parse) -> None:
    src = 'source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/x.sh"\n'
    assert [r.module for r in refs(bash(src), RefKind.IMPORT)] == ["$/lib/x.sh"]


def test_calls_name_functions_and_leave_out_builtins_and_system_commands(bash: Parse) -> None:
    calls = {(r.name, r.enclosing) for r in refs(bash(SOURCE), RefKind.CALL)}
    assert calls == {("fmt_name", "build"), ("build", "main"), ("main", None), ("cleanup", None)}
