# Settings come from a KEY=value file; the environment wins over the file.
source "$(dirname "${BASH_SOURCE[0]}")/log.sh"

BACKUP_COMPRESSION="${BACKUP_COMPRESSION:-gzip}"
BACKUP_KEEP="${BACKUP_KEEP:-7}"

load_config() {
  local file="$1"
  [[ -z "$file" ]] && return 0
  [[ -r "$file" ]] || die "cannot read config $file"
  # shellcheck disable=SC1090
  source "$file"
  validate_config
}

validate_config() {
  case "$BACKUP_COMPRESSION" in
    gzip|xz|none) ;;
    *) die "unknown compression $BACKUP_COMPRESSION" ;;
  esac
}
