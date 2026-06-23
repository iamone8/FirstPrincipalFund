#!/usr/bin/env sh
set -eu

: "${DATABASE_URL:?DATABASE_URL is required}"
: "${BACKUP_ROOT:?BACKUP_ROOT is required}"

mkdir -p "$BACKUP_ROOT"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output="$BACKUP_ROOT/database-$timestamp.sql"
pg_dump "$DATABASE_URL" > "$output"
sha256sum "$output" > "$output.sha256"
echo "$output"
