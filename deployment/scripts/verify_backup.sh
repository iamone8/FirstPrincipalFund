#!/usr/bin/env sh
set -eu

file="${1:-}"
if [ -z "$file" ] || [ ! -f "$file" ]; then
  echo "Usage: verify_backup.sh /path/to/backup-file" >&2
  exit 2
fi

if [ -f "$file.sha256" ]; then
  sha256sum -c "$file.sha256"
else
  sha256sum "$file"
fi
