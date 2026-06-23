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
