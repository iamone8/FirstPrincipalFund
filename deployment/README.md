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

## Milestone 28 Staging Readiness

Before a real staging handoff, run the blocker-resolution and clean-source readiness layer:

```powershell
python manage.py source_handoff_snapshot
python manage.py staging_readiness_scan --fail-on-critical
python manage.py large_static_asset_decision --decision keep_in_git
python manage.py generate_staging_readiness_pack --generate-archive
python manage.py staging_readiness_gate --fail-on-critical
```

The readiness archive is a protected app download. It excludes secrets, databases, protected media contents, backups, exports, ZIP archives, dependency caches, and member-sensitive data by default.

## Milestone 29 Readiness Closure

Before any later real staging handoff, close or formally accept the local readiness blockers:

```powershell
python manage.py readiness_blocker_detail --format text
python manage.py create_readiness_closure_plan --seed-items
python manage.py execute_readiness_closure_plan --plan PLAN-... --auto-accept-local-only
python manage.py rerun_readiness_gate --generate-pack
python manage.py create_readiness_go_no_go --scope staging_readiness_only --conditional
python manage.py readiness_closure_status
```

The closure evidence archive is a protected app download and excludes `.env`, `.env.production`, `.env.staging`, database files, protected media contents, backups, exports, dependency caches, generated ZIP archives, secrets, and member-sensitive records. Internal staging go/no-go approval does not deploy anything and must not be treated as security, legal, tax, accounting, or investment assurance.

Reverse proxy examples:

- `deployment/Caddyfile.example`
- `deployment/nginx.conf.example`

Production-like settings expect `SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https")` behind the later HTTPS reverse proxy. Validate `/health/` through the proxy in the later real staging milestone.

## Milestone 30 Staging Activation Rehearsal

Milestone 30 records real staging VPS rehearsal evidence without deploying production:

```powershell
python manage.py seed_milestone30_demo --generate-archive
python manage.py staging_deployment_rehearsal --generate-archive
python manage.py staging_remote_preflight
python manage.py staging_smoke_test --base-url http://localhost:8000
python manage.py staging_backup_restore_drill
python manage.py create_staging_activation_approval --conditional
```

`staging_remote_preflight --execute` records an explicit execute flag, but the app still does not run automated remote shell deployment commands. Store real `.env.staging`, SSH keys, passwords, tokens, SMTP secrets, and database passwords outside the repository and outside the database.

## Milestone 31 Local Cloudflare Access Window Mode

Milestone 31 defers real VPS work and adds local-online operation through Cloudflare Tunnel and Cloudflare Access. The app records profile, Cloudflare Access evidence, allowed users, preflight, backups, incidents, notifications, lifecycle decisions, and protected archives.

Use:

```powershell
if (-not (Test-Path .env.local_online)) { Copy-Item .env.local_online.example .env.local_online }
# Fill local secrets privately; do not replace an existing env file.
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml up -d
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml exec web python manage.py local_online_settings_check --format json
docker compose exec web python manage.py local_access_window_preflight --fail-on-critical
```

`--env-file` only provides interpolation values. The explicit local-online override forwards them to Django, normalizes its existing aliases, and preserves the base database, volumes, and other service settings. A nonempty Django secret must be supplied privately. The real env file remains ignored. Normal development still uses `docker compose up -d`; after using the override, keep the tunnel stopped and run `docker compose down` followed by `docker compose up -d` to restore development configuration. Never add `-v` when preserving data.

Inspect the check's JSON status and individual checks even if its process exits zero. This is not an external-access approval. M32 now uses collectstatic, Gunicorn and WhiteNoise in the local-online override, with a dedicated static volume and localhost-only origin ports. Production/staging profiles remain unchanged. Real Cloudflare HTTPS/OTP/Django TOTP/shutdown verification is still operator-performed, never inferred from automated tests.

M32 requires Compose 2.24.4+ for `!override` port replacement. Keep `STATIC_ROOT=/app/staticfiles` with the supplied static volume. Recreate the web service after code/static changes. Normal base Compose retains its existing development behavior; do not expose it through a tunnel.

The [Founder-only live pilot runbook](../docs/founder-only-live-access-pilot.md) documents preparation, non-waivable backup/2FA/Access gates, exact commands and manual signoff. No Cloudflare setup or tunnel operation is automated. No VPS/production deployment or additional users are enabled.

Cloudflare Tunnel start/stop is manual and must be confirmed in the app:

```powershell
docker compose exec web python manage.py open_local_access_window --confirm-tunnel-running
docker compose exec web python manage.py close_local_access_window --confirm-tunnel-stopped --incidents-reviewed
docker compose exec web python manage.py generate_local_access_window_archive
```

Do not commit `.env.local_online`, Cloudflare API tokens, tunnel credentials, database files, backups, protected media, generated archives, or member-sensitive exports. Do not use router port forwarding. See `docs/cloudflare-tunnel-local-access-window-mode.md`.

## M33 Three-User Read-Only Pilot

The [M33 runbook](../docs/three-user-read-only-pilot.md) adds exactly three existing
identities, current Access evidence, mandatory Dashboard V2
(`feature_minimal_dashboard_v2=True` in the private persistent local-online file),
external write freeze, per-user observations and immutable signoff. Recreate the
web service with both local-online Compose files after reviewing migrations/code;
an `exec -e` override does not change serving workers. Keep global external users
and development 2FA bypass false. No Compose bindings, secrets or Cloudflare
configuration are changed by this milestone. cloudflared service start/stop is
manual, never performed by application code. No real pilot is created by tests.
