# Copy an archive to a destination: a directory, or user@host:path over ssh.
source "${BASH_SOURCE%/*}/log.sh"
source "${BASH_SOURCE%/*}/config.sh"

upload_archive() {
  local archive="$1" dest="$2"
  case "$dest" in
    *:*) upload_remote "$archive" "$dest" ;;
    *) upload_local "$archive" "$dest" ;;
  esac
  prune_old "$dest"
}

upload_local() {
  mkdir -p "$2"
  cp "$1" "$2/"
  log_info "copied to $2"
}

upload_remote() {
  scp -q "$1" "$2" || die "upload to $2 failed"
  log_info "uploaded to $2"
}

prune_old() {
  local dest="$1"
  [[ "$dest" == *:* ]] && return 0
  ls -1t "$dest" | tail -n "+$((BACKUP_KEEP + 1))" | while read -r old; do
    rm -f "$dest/$old"
    log_info "pruned $old"
  done
}
