# Timestamped logging to standard error.

_stamp() {
  date -u +"%Y-%m-%dT%H:%M:%SZ"
}

log_info() {
  printf '%s INFO  %s\n' "$(_stamp)" "$*" >&2
}

log_error() {
  printf '%s ERROR %s\n' "$(_stamp)" "$*" >&2
}

die() {
  log_error "$@"
  exit 1
}
