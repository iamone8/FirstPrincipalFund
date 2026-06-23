#!/usr/bin/env sh
set -eu

: "${MEDIA_ROOT:?MEDIA_ROOT is required}"
: "${BACKUP_ROOT:?BACKUP_ROOT is required}"

mkdir -p "$BACKUP_ROOT"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output="$BACKUP_ROOT/media-$timestamp.tar.gz"
tar -czf "$output" -C "$MEDIA_ROOT" .
sha256sum "$output" > "$output.sha256"
echo "$output"
