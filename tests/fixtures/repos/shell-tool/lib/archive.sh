# Build and check the tar archive of a directory.
source "${BASH_SOURCE%/*}/log.sh"
source "${BASH_SOURCE%/*}/config.sh"

archive_name() {
  local dir="$1"
  echo "$(basename "$dir")-$(date -u +%Y%m%d).tar$(archive_suffix)"
}

archive_suffix() {
  case "$BACKUP_COMPRESSION" in
    gzip) echo ".gz" ;;
    xz) echo ".xz" ;;
    *) echo "" ;;
  esac
}

make_archive() {
  local dir="$1" out
  [[ -d "$dir" ]] || die "not a directory: $dir"
  out="${TMPDIR:-/tmp}/$(archive_name "$dir")"
  tar -cf "$out" -C "$dir" .
  echo "$out"
}

verify_archive() {
  local file="$1"
  tar -tf "$file" > /dev/null || die "corrupt archive $file"
  log_info "verified $file"
}
