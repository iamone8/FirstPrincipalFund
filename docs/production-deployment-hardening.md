# Production Deployment Hardening

Milestone 26 prepares First Principal Fund for a later staging/VPS deployment. It does not deploy servers, configure DNS, issue SSL certificates, provision cloud resources, send payments, repair data, or mutate financial source records.

## Settings Structure

- `first_principal_fund.settings` remains the local development default.
- `first_principal_fund.settings_dev` is an explicit development alias.
- `first_principal_fund.settings_test` is for test-only overrides.
- `first_principal_fund.settings_prod` is the fail-fast production settings module.

Production settings require environment variables for `SECRET_KEY`, `DATABASE_URL`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, SMTP settings, `STATIC_ROOT`, `MEDIA_ROOT`, `PROTECTED_MEDIA_ROOT`, and `BACKUP_ROOT`. Real secrets must not be committed.

## Commands

```powershell
docker compose exec web python manage.py seed_milestone26_demo
docker compose exec web python manage.py production_settings_check
docker compose exec web python manage.py production_preflight --environment staging
docker compose exec web python manage.py email_preflight
docker compose exec web python manage.py protected_media_check
docker compose exec web python manage.py deployment_hardening_status
```

`email_preflight` validates configuration only by default. It sends a test email only with:

```powershell
docker compose exec web python manage.py email_preflight --send-test --to admin@example.com
```

## Routes

- `/health/` public safe JSON healthcheck.
- `/health/deep/` protected deeper health status.
- `/deployment-hardening/`
- `/deployment-hardening/preflight/`
- `/deployment-hardening/settings/`
- `/deployment-hardening/reports/`
- `/deployment-hardening/runbook/`

Founder Admin can manage preflight records. Treasurer, Secretary, and Auditor can view according to staff policy. Auditor remains read-only. Members and applicants are blocked.

## Docker Production Readiness

`docker-compose.prod.yml` uses `gunicorn`, `.env.production`, PostgreSQL healthchecks, web healthchecks, named volumes for static/media/backups/exports, and an optional Caddy reverse-proxy profile. Migrations and `collectstatic` are explicit documented steps, not hidden in the web startup command.

Example env files:

- `.env.production.example`
- `.env.staging.example`

Reverse proxy and safe script examples:

- `deployment/Caddyfile.example`
- `deployment/scripts/backup_database.sh`
- `deployment/scripts/backup_media.sh`
- `deployment/scripts/backup_full.sh`
- `deployment/scripts/restore_database_dry_run.sh`
- `deployment/scripts/verify_backup.sh`

Restore scripts default to dry-run/test database behavior and do not overwrite the active database.

## Protected Media

Production preflight checks validate `MEDIA_ROOT`, `PROTECTED_MEDIA_ROOT`, backup roots, and protected download expectations. Sensitive evidence, statement PDFs, export packs, simulation archives, and backup/export files remain served through authorized Django routes.

## Healthcheck

`/health/` returns safe JSON with app status, database status, static/protected-media configuration booleans, timestamp, and version placeholder. It does not expose environment variables, secret values, SMTP passwords, or database URLs.

## Limitations

- Production preflight is readiness evidence, not a guarantee of security, accounting correctness, legal compliance, or deployment success.
- SMTP test sending is explicit only.
- CSP is a practical local-static policy and should be browser-tested again in staging.
- Real VPS/staging deployment, DNS, SSL automation, monitored backup infrastructure, external SMTP provider setup, and restore drills remain future work.
- Backups must be restore-tested before external users are allowed.
