# Production Deployment Hardening

Milestone 26 prepares First Principal Fund for a later staging/VPS deployment. It does not deploy servers, configure DNS, issue SSL certificates, provision cloud resources, send payments, repair data, or mutate financial source records.

## Settings Structure

- `first_principal_fund.settings` remains the local development default.
- `first_principal_fund.settings_dev` is an explicit development alias.
- `first_principal_fund.settings_test` is for test-only overrides.
- `first_principal_fund.settings_prod` is the fail-fast production settings module.

Production settings require environment variables for `SECRET_KEY`, `DATABASE_URL`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, SMTP settings, `STATIC_ROOT`, `MEDIA_ROOT`, `PROTECTED_MEDIA_ROOT`, and `BACKUP_ROOT`. Real secrets must not be committed.

Production preflight references the latest staging source-handoff result by default. Run the full source-control scan explicitly with `python manage.py git_source_handoff_check`; set `RUN_GIT_SOURCE_HANDOFF_IN_PREFLIGHT=True` only when the full Git scan should run inside `production_preflight`.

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
## Milestone 27 Staging Integration

Deployment Hardening now surfaces the latest staging deployment dry-run status and includes a GitHub source handoff preflight item for new preflight runs. This is additive readiness evidence only; old preflight records are not retroactively changed.

Use:

```powershell
python manage.py git_source_handoff_check
python manage.py staging_deployment_dry_run --profile "Local Staging Dry Run"
python manage.py staging_deployment_status
```

Do not commit `.env`, runtime databases, media/protected files, backups, exports, dependency caches, or generated ZIP archives. Real staging/VPS deployment remains a later milestone.

## Milestone 28 Staging Readiness Integration

Staging Readiness consumes production preflight status as one blocker source. Run:

```powershell
python manage.py staging_readiness_scan
python manage.py staging_readiness_status
```

Critical hardening failures become staging readiness blockers until resolved or explicitly accepted through the readiness workflow.

## Milestone 29 Readiness Closure Integration

Production preflight blockers feed the Readiness Closure Center. Run:

```powershell
python manage.py readiness_blocker_detail --format text
python manage.py create_readiness_closure_plan --seed-items
python manage.py execute_readiness_closure_plan --plan PLAN-... --auto-accept-local-only
python manage.py rerun_readiness_gate --generate-pack
```

Missing real staging secrets, SMTP sandbox credentials, reverse-proxy proof, and other local-only/future-staging-only failures may be accepted temporarily only with reason, expiry, and clear conditions. Real code/configuration defects should stay open until fixed. Accepted risks are operational records only and are not security, legal, tax, accounting, or investment assurance.

## Milestone 30 Staging Activation Integration

Deployment hardening status is now referenced by staging activation rehearsal steps and evidence archives. Run:

```powershell
python manage.py staging_deployment_rehearsal --generate-archive
python manage.py staging_activation_status
```

Remote execution remains disabled by default. Real SSH keys, tokens, SMTP passwords, and database credentials must never be stored in the database or repository.
