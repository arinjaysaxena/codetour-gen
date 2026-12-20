#!/usr/bin/env bash
# Back up a directory: bin/backup.sh [-c config] <source-dir> <destination>
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/lib/log.sh"
source "$ROOT/lib/config.sh"
source "$ROOT/lib/archive.sh"
source "$ROOT/lib/upload.sh"

usage() {
  echo "usage: backup.sh [-c config] <source-dir> <destination>" >&2
  exit 2
}

main() {
  local config=""
  while getopts "c:" opt; do
    case "$opt" in
      c) config="$OPTARG" ;;
      *) usage ;;
    esac
  done
  shift $((OPTIND - 1))
  [[ $# -eq 2 ]] || usage

  load_config "$config"
  log_info "backing up $1"
  local archive
  archive="$(make_archive "$1")"
  verify_archive "$archive"
  upload_archive "$archive" "$2"
  log_info "done: $archive"
}

main "$@"
