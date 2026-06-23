# Deployment Hardening Runbook

Milestone 26 prepares the app for a later staging/VPS deployment. It does not deploy servers, issue DNS records, issue SSL certificates, or send payments.

Use `.env.production.example` as a template. Replace every placeholder and keep real secrets outside source control.

Recommended sequence:

1. Copy `.env.production.example` to `.env.production`.
2. Set `DJANGO_SETTINGS_MODULE=first_principal_fund.settings_prod`.
3. Run `docker compose -f docker-compose.prod.yml run --rm web python manage.py production_settings_check`.
4. Run `docker compose -f docker-compose.prod.yml run --rm web python manage.py collectstatic --noinput`.
5. Run migrations explicitly: `docker compose -f docker-compose.prod.yml run --rm web python manage.py migrate`.
6. Run `docker compose -f docker-compose.prod.yml up --build`.
7. Run `python manage.py production_preflight --environment staging`.

Backups and restore tests must be verified before external users are allowed. Restore scripts in `deployment/scripts/` default to dry-run or explicit output paths and must not overwrite the active database.

## Milestone 27 Staging Dry Run

Milestone 27 adds local staging rehearsal only. It does not provision a VPS, change DNS, request SSL certificates, or expose external users.

Run these checks before a later real staging deployment:

```powershell
python manage.py git_source_handoff_check --fail-on-risk
python manage.py staging_env_template_check
python manage.py staging_deployment_dry_run --profile "Local Staging Dry Run" --generate-archive
python manage.py staging_deployment_status
```

Keep `.env`, `.env.staging`, `.env.production`, databases, protected media, backups, exports, dependency caches, and ZIP archives out of Git. Use the placeholder-only `.env.staging.example` and `.env.production.example` files for handoff.

Reverse proxy examples:

- `deployment/Caddyfile.example`
- `deployment/nginx.conf.example`

Production-like settings expect `SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https")` behind the later HTTPS reverse proxy. Validate `/health/` through the proxy in the later real staging milestone.
