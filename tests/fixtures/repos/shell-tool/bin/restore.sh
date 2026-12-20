#!/usr/bin/env bash
# Restore an archive: bin/restore.sh <archive> <target-dir>
set -euo pipefail

. "$(dirname "$0")/../lib/log.sh"
. "$(dirname "$0")/../lib/archive.sh"

restore() {
  local archive="$1" target="$2"
  verify_archive "$archive"
  mkdir -p "$target"
  tar -xf "$archive" -C "$target"
  log_info "restored $archive into $target"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  [[ $# -eq 2 ]] || die "usage: restore.sh <archive> <target-dir>"
  restore "$@"
fi
