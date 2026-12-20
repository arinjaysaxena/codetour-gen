# Minimal assertions for the shell tests.
source "${BASH_SOURCE%/*}/log.sh"

assert_equals() {
  [[ "$1" == "$2" ]] || die "expected '$1' but got '$2'"
}
