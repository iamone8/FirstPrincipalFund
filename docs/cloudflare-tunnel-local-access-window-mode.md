# Cloudflare Tunnel Local Access Window Mode

Milestone 31 pivots the current operating model away from immediate VPS staging. The portal remains hosted locally and is exposed only during approved access windows through Cloudflare Tunnel, with Cloudflare Access in front of Django.

Target values:

- Hostname: `portal.firstprincipalfund.co.uk`
- Tunnel name: `fpf-local-access-window`
- Cloudflare Access application: `First Principal Fund Portal`

This milestone does not integrate with the Cloudflare API, does not start or stop `cloudflared`, does not store Cloudflare tokens or tunnel credentials, does not use router port forwarding, and does not deploy to a VPS/cloud host.

## Required Manual Cloudflare Setup

Create the tunnel and Cloudflare Access application outside the app. Cloudflare Access must authenticate approved users before the Django login page is reachable. Use exact email allowlists or equivalent explicit identity rules. Do not use wildcard email domains.

Router port forwarding is not allowed because it exposes the local network directly. Django `runserver` should not be exposed publicly; local-online mode should run through Docker and be reachable only through the Cloudflare Tunnel.

## Local-Online Environment

Keep Cloudflare Tunnel stopped during configuration validation. Copy the safe example only if there is no existing local-online env file, then supply local secrets privately:

```powershell
if (-not (Test-Path .env.local_online)) { Copy-Item .env.local_online.example .env.local_online }
```

The real `.env.local_online` is ignored by Git. Do not commit it.

Start local-online Docker mode with both Compose files in this order:

```powershell
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml up -d
docker compose --env-file .env.local_online -f docker-compose.yml -f docker-compose.local-online.yml exec web python manage.py local_online_settings_check --format json
```

Compose `--env-file` supplies interpolation values; it does not automatically inject all variables into the container. The explicit override forwards DEBUG, hosts, CSRF origins, secure cookies, the proxy HTTPS header, 2FA policy, external-user policy, local-access-window settings, and storage paths. It normalizes the canonical and `DJANGO_` aliases according to the existing settings parser. The Django secret is required from the private environment, never copied into the override. Database configuration, volumes, email configuration, and other base service settings are inherited. There is no Redis service in this configuration.

Inspect the JSON payload: `status` must be `passed`, with no critical failures or high warnings. Do not rely on exit code alone. Secure cookies require HTTPS for browser authentication; a plain-HTTP localhost login is not verification of the real Cloudflare HTTPS flow. The proxy header is appropriate only behind a trusted proxy; this repair is not authorization to expose `runserver` or the Docker ports publicly.

The pre-M32 baseline repair did not change static serving or approve live access. M32 now builds on that baseline with Gunicorn, collectstatic and WhiteNoise in this same override, plus localhost-only port bindings. Real external static serving, Cloudflare HTTPS login CSRF, One-Time PIN, Founder-only Django login/TOTP and shutdown/unreachability remain manual observations until the operator records them. Follow the [Founder-only live pilot runbook](founder-only-live-access-pilot.md), not demo seed flows, for M32.

### Normal Development

Normal development still uses the unchanged base Compose file. To switch back after using local-online mode, first ensure the tunnel is stopped, then:

```powershell
docker compose down
docker compose up -d
docker compose exec web python manage.py check
```

Do not use `down -v`: the database and protected storage volumes must be retained. Do not expose development mode through a tunnel. `exec` uses the already-running container's environment; it cannot switch modes. Recreate with the appropriate `up -d` command whenever changing modes or environment values.

### Demo Data

The base startup command already runs migrations. Seed only a dedicated disposable demo database, not the active operator database during a configuration repair:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone31_demo
```

## Preflight

```powershell
docker compose exec web python manage.py local_online_settings_check
docker compose exec web python manage.py local_access_window_preflight --fail-on-critical
```

Preflight checks settings, health, database connectivity, migration drift, Cloudflare Access evidence, allowed users, backup evidence, notification records, emergency shutdown checklist, protected media configuration, and confirms that no VPS deployment is active for this mode.

The preflight never starts Cloudflare Tunnel.

## Opening A Window

Before opening:

- Window is approved.
- Allowed users exist.
- Cloudflare Access evidence is verified.
- Local-online settings pass.
- Preflight passes or accepted risk is recorded.
- Pre-window backup evidence exists or accepted risk is recorded.
- Emergency shutdown checklist exists.

Then manually start Cloudflare Tunnel outside the app and record confirmation:

```powershell
docker compose exec web python manage.py open_local_access_window --confirm-tunnel-running
```

## Closing A Window

Manually stop Cloudflare Tunnel outside the app, record post-window backup evidence or accepted risk, review incidents, then close:

```powershell
docker compose exec web python manage.py close_local_access_window --confirm-tunnel-stopped --incidents-reviewed
```

Generate evidence:

```powershell
docker compose exec web python manage.py generate_local_access_window_archive
docker compose exec web python manage.py finalise_local_access_window
```

## Emergency Shutdown

Emergency shutdown remains manual in this milestone:

1. Stop Cloudflare Tunnel manually.
2. Confirm the public hostname no longer reaches Django.
3. Notify approved users.
4. Record an incident.
5. Take a post-event backup.
6. Generate/finalise evidence when stable.

The app records the decisions and evidence. It does not kill local processes.

## Evidence Archive

The protected archive includes profile summaries, Cloudflare Access evidence summaries, window lifecycle records, allowed-user summaries, checklist results, preflight results, settings summary, backup evidence summary, notifications, incidents, decisions, and documentation index.

The archive excludes `.env` files, Cloudflare tokens, tunnel credentials, databases, raw protected media, raw backups, nested zip files, dependency caches, and unnecessary member-sensitive data.

## Future Automation

Future milestones may add Cloudflare API validation, richer operator checklists, and controlled external-user windows. Cloud/VPS migration remains possible later, but it is deferred.
