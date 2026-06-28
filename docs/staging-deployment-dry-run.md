# Staging Deployment Dry Run

Milestone 27 adds a local staging deployment rehearsal and GitHub source handoff workflow. It does not deploy First Principal Fund, provision a VPS, change DNS, issue SSL certificates, expose external users, or run payment/banking integrations.

## Purpose

The dry run checks whether the repository, environment templates, production-like settings, Docker production compose file, static assets, migrations, health checks, SMTP sandbox settings, protected media plan, backup/restore dry-run plan, reverse proxy examples, production preflight, and production simulation evidence are ready for a later real staging deployment.

The staging dry run is readiness evidence, not a guarantee of security, compliance, legal treatment, accounting treatment, or production safety.

## GitHub Source Handoff

The source handoff command uses local Git only and does not require internet access:

```powershell
python manage.py git_source_handoff_check
python manage.py git_source_handoff_check --format json
python manage.py git_source_handoff_check --fail-on-risk
```

It checks for a Git repository, branch, commit, origin remote, GitHub remote shape, working tree summary, `.gitignore`, `.dockerignore`, env examples, forbidden tracked files, and large static files.

The development Docker image includes `git` so the check can inspect the bind-mounted source checkout. On slow Windows/OneDrive mounts, the optional tracked-modification scan may time out; forbidden tracked-file detection still uses `git ls-files` and remains the authoritative source-handoff safety check.

Never commit real secrets or runtime data. Forbidden tracked paths include `.env`, `.env.production`, `.env.staging`, `.sqlite_deps/`, `.verify_deps/`, `.local_deps/`, `db.sqlite3`, `*.sqlite3`, `media/`, `protected/`, `backups/`, `exports/`, `*.zip`, `__pycache__/`, `.venv/`, and `node_modules/`.

Allowed placeholder env examples are `.env.example`, `.env.production.example`, and `.env.staging.example`.

The local login background video at `static/videos/login_background.mp4` is intentionally checked as a large static asset. If GitHub/browser upload limits become a problem, move it later through an approved static/media strategy before real staging.

Milestone 28 adds a persistent readiness decision for this file. Record it with:

```powershell
python manage.py large_static_asset_decision --decision keep_in_git
```

Other supported decisions are `compress_before_staging`, `move_to_lfs_later`, `move_to_deployment_storage_later`, and `external_storage_future_decision`. The command records the decision only; it does not compress, upload, remove, or enable Git LFS.

## Environment Templates

Use `.env.staging.example` as the staging placeholder template. It must contain placeholders only:

```powershell
python manage.py staging_env_template_check
```

Real `.env.staging` and `.env.production` files must remain outside source control.

## Dry Run Workflow

Seed demo records:

```powershell
python manage.py seed_milestone27_demo
```

Run a staging dry run:

```powershell
python manage.py staging_deployment_dry_run --profile "Local Staging Dry Run"
python manage.py staging_deployment_dry_run --profile "Local Staging Dry Run" --generate-archive
python manage.py staging_deployment_status
```

Generate an archive for an existing dry run:

```powershell
python manage.py generate_staging_artifact --dry-run FPF-STAGE-RUN-...
python manage.py generate_staging_artifact --latest
```

The dry run may create staging profile, dry-run, step, decision, and artifact records. It must not mutate financial source records, posted ledger transactions, closed valuations, published statements, protected source files, or backups.

## Evidence Archive

The protected ZIP includes:

- `README.txt`
- `manifest.json`
- `git_source_status.json`
- `forbidden_files_report.csv`
- `large_files_report.csv`
- `env_template_check.json`
- `production_settings_check.json`
- `docker_compose_report.json`
- `collectstatic_report.txt`
- `migration_plan_report.txt`
- `healthcheck_report.json`
- `smtp_sandbox_report.json`
- `protected_media_report.json`
- `backup_restore_drill_report.txt`
- `reverse_proxy_report.txt`
- `production_preflight_summary.csv`
- `production_simulation_summary.csv`
- `staging_dry_run_steps.csv`
- `staging_dry_run_summary.json`
- `command_outputs.txt`
- `docs_index.txt`

It excludes `.env`, `.env.production`, `.env.staging`, database dumps, protected media contents, backups, exports, and member-sensitive data by default. Downloads are protected through `/staging-deployment/artifacts/<id>/download/`.

## Routes

- `/staging-deployment/`
- `/staging-deployment/profiles/`
- `/staging-deployment/dry-runs/`
- `/staging-deployment/reports/`
- `/staging-deployment/runbook/`
- `/staging-readiness/`

Founder Admin can manage. Treasurer, Secretary, and Auditor can view. Auditor remains read-only. Members cannot access.

Use `docs/staging-readiness-blocker-resolution.md` for the Milestone 28 blocker-resolution, source snapshot, protected readiness pack, and readiness gate workflow.

Use `docs/critical-readiness-blocker-closure.md` for the Milestone 29 closure plan, accepted-risk expiry, readiness gate rerun, protected closure archive, and internal staging go/no-go approval workflow.

## Reports

CSV reports cover profiles, dry runs, steps, failed steps, Git source handoff, artifacts, and decision timelines.

## Limitations

This milestone does not run a real Docker production deployment, perform a real restore, issue SSL certificates, configure DNS, send SMTP test mail unless explicitly requested elsewhere, or invite real external users. Use a private GitHub repository for source handoff. Milestone 29 go/no-go approval is internal readiness approval only and does not deploy anything.

## Milestone 30 Staging Activation

Milestone 30 adds `/staging-activation/` for real staging VPS rehearsal records after the local dry run and readiness closure layers. It records server profile placeholders, rehearsal steps, remote preflight planning, local smoke tests, non-destructive backup/restore drill evidence, protected activation archive, and internal go/no-go approval.

Use `docs/real-staging-vps-deployment-rehearsal.md` for the current workflow.
