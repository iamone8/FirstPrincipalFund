# Backup, Restore, Export, And Deployment Readiness

Milestone 11 adds operational resilience foundations for First Principal Fund. Backups and exports contain sensitive financial, member, security, governance, and statement data, so they are stored outside public media paths and downloaded only through protected views.

## Backup Types

- Database backup: created with `pg_dump` when PostgreSQL tooling is available; otherwise falls back to Django `dumpdata` for local smoke tests.
- Media backup: ZIP archive of `MEDIA_ROOT`, including generated PDFs and uploaded evidence files.
- Full backup: ZIP manifest that includes generated database and media backup artifacts.
- Data export: ZIP of CSV files for a selected data domain.

Default local paths are `backups/` and `exports/`. Docker uses `/app/backups` and `/app/exports` with persistent volumes.

## Commands

Run these in Docker for the main development environment:

```powershell
docker compose exec web python manage.py backup_database --notes "Manual pre-live backup"
docker compose exec web python manage.py backup_media --notes "Manual media backup"
docker compose exec web python manage.py backup_full --notes "Full backup before deployment"
docker compose exec web python manage.py verify_backup --reference BACKUP-...
docker compose exec web python manage.py export_fund_data --type ledger --notes "Ledger review export"
docker compose exec web python manage.py cleanup_old_backups --days 30 --dry-run
docker compose exec web python manage.py cleanup_old_backups --days 30 --confirm
docker compose exec web python manage.py operations_status
```

`cleanup_old_backups` archives matching backup records only when `--confirm` is supplied. It does not remove files in Milestone 11.

## Protected Downloads

Backups and exports are not served from `MEDIA_URL`.

- Founder Admin can create, verify, restore-test, and download backups and exports.
- Treasurer can view operations status and create/download finance exports.
- Auditor can view operations history and download allowed audit/finance exports, but cannot create backups.
- Founder Member and applicant users cannot access operations pages.

Each backup/export request, completion, verification, restore-test action, cleanup action, and download creates an audit log.

## Safe Restore Procedure

Milestone 11 does not include an automatic restore command that overwrites the active database. Use a separate restore environment for tests.

Database restore test outline:

1. Create a new temporary PostgreSQL database or Docker Compose project.
2. Copy the selected backup artifact into the temporary environment.
3. If the backup is a `pg_dump` custom-format file, restore with:

```powershell
pg_restore --clean --if-exists --dbname postgresql://USER:PASSWORD@HOST:5432/TEMP_DB backup-file
```

4. If the backup was created through Django `dumpdata`, restore into an empty migrated database with:

```powershell
python manage.py migrate
python manage.py loaddata backup-file.json
```

5. Compare expected row counts, key fund records, users, ledgers, statements, governance documents, security logs, and audit logs.
6. Record the result in `/operations/restore-tests/` or by using the backup detail restore-test action.

Never restore into the active production database during a test.

## Media Restore

Extract the media ZIP into a separate staging media directory first, then compare expected statement PDFs, governance files, and bank import files. Only replace production media after a verified backup, downtime window, and rollback copy.

## Deployment Readiness

Before live use:

- Copy `.env.production.example` to `.env.production` and replace secrets.
- Set `DJANGO_DEBUG=False`.
- Set `SECURITY_DEVELOPMENT_2FA_BYPASS=False`.
- Use HTTPS through Nginx, Caddy, or another reverse proxy.
- Keep PostgreSQL, media, backup, export, and static volumes persistent.
- Run `collectstatic`.
- Run `python manage.py check --deploy`.
- Run a database backup, media backup, full backup, verification, and restore test.
- Confirm `/operations/status/` has no stale-backup warning.

`docker-compose.prod.yml` is a deployment readiness template. For real hosting, place Django behind a reverse proxy with HTTPS and use a production WSGI/ASGI server before accepting live traffic.

## Disaster Scenarios

- Laptop lost: recover repository, `.env.production` from the secure password manager, PostgreSQL volume or latest database backup, media backup, then verify checksums.
- Database corrupted: stop writes, take a forensic copy, restore latest verified database backup into a separate environment, validate row counts, then plan cutover.
- Accidental deletion: use audit logs to identify scope, restore affected records in staging, then apply a controlled correction or full restore if needed.
- Media/PDF loss: restore media ZIP to staging, verify file hashes and protected routes, then copy missing files back.
- Bad deployment: roll back container image/config, restore previous `.env.production` and static assets, run smoke checks.
- Admin locked out: use the documented security unlock/reset commands, then audit the recovery action.

## Recovery Expectations

For the current project size, database and media backups should complete in minutes. Restore time depends on file size and target hardware. A live fund should define recovery time and recovery point targets before production use.

## Pre-Live Pilot Checklist

- Seed demo data and run full tests in Docker/PostgreSQL.
- Create and verify database, media, and full backups.
- Perform a restore test in a separate database.
- Confirm Founder Admin can download backup/export files.
- Confirm Auditor is read-only and members are blocked.
- Store production secrets outside the repository.
- Confirm backups and exports are excluded by `.gitignore`.

## Recommended Rollback Checklist

- Stop new writes.
- Preserve current database/media state before any rollback.
- Restore the last known-good code and environment file.
- Run migrations only if they are known safe for the rollback target.
- Verify login, dashboard, operations status, contribution, statement, governance, onboarding, and security pages.
- Record the incident and recovery notes in the audit trail or governance records.
