#!/usr/bin/env sh
set -eu

if [ "${CONFIRM_RESTORE:-}" = "RESTORE_ACTIVE_DATABASE" ]; then
  echo "Destructive active database restore is intentionally not implemented by Milestone 26." >&2
  exit 2
fi

: "${DATABASE_URL:?DATABASE_URL is required}"
: "${RESTORE_TEST_DATABASE_URL:?RESTORE_TEST_DATABASE_URL is required for dry-run restore tests}"

backup_file="${1:-}"
if [ -z "$backup_file" ] || [ ! -f "$backup_file" ]; then
  echo "Usage: restore_database_dry_run.sh /path/to/backup.sql" >&2
  exit 2
fi

psql "$RESTORE_TEST_DATABASE_URL" -v ON_ERROR_STOP=1 -f "$backup_file" >/dev/null
echo "Dry-run restore loaded into RESTORE_TEST_DATABASE_URL only."
