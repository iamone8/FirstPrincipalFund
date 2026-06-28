# Real Staging VPS Deployment Rehearsal

Milestone 30 records the first real staging VPS activation rehearsal layer. It may document real staging server placeholders and local rehearsal evidence, but it must not deploy production, change DNS, issue SSL certificates, open external-user access, store secrets, or mutate financial source records.

## Commands

```powershell
python manage.py seed_milestone30_demo --generate-archive
python manage.py create_staging_server_profile --name "Local VPS Rehearsal"
python manage.py staging_deployment_rehearsal --generate-archive
python manage.py staging_remote_preflight
python manage.py staging_remote_preflight --execute
python manage.py staging_smoke_test --base-url http://localhost:8000
python manage.py staging_backup_restore_drill
python manage.py generate_staging_activation_archive
python manage.py create_staging_activation_approval --conditional
python manage.py staging_activation_status
```

`--execute` records explicit intent only. Automated remote shell execution is intentionally not implemented in Milestone 30.

## Routes

- `/staging-activation/`
- `/staging-activation/profiles/`
- `/staging-activation/rehearsals/`
- `/staging-activation/remote-checks/`
- `/staging-activation/smoke-tests/`
- `/staging-activation/backup-restore/`
- `/staging-activation/approvals/`
- `/staging-activation/reports/`
- `/staging-activation/runbook/`

Founder Admin can manage. Treasurer, Secretary, and Auditor can view. Auditor remains read-only. Members and applicants cannot access.

## Evidence Archive

The protected ZIP includes README, manifest, server profile summary, rehearsal summary, step CSV, source handoff summary, accepted risks review, environment plan, Docker/build/migration/static/reverse-proxy/healthcheck/SMTP/protected-media/backup/restore/smoke-test/approval/rollback summaries, command outputs, and docs index.

The archive excludes `.env`, `.env.production`, `.env.staging`, databases, protected media contents, backups, exports, dependency caches, generated ZIP archives, secrets, and member-sensitive data.

## Manual Workflow

1. Create or seed a redacted staging server profile.
2. Create and run a plan-only/local staging activation rehearsal.
3. Run the remote preflight record. Do not store SSH private keys, passwords, tokens, SMTP passwords, or database passwords.
4. Run local smoke checks and a non-destructive backup/restore drill.
5. Generate the protected staging activation evidence archive.
6. Create, submit, and conditionally approve or reject the staging activation go/no-go record.
7. Keep external users disabled until a later explicitly scoped milestone.

## Limitations

This milestone does not provision a VPS, perform production deployment, open external access, execute automated remote deployment commands, configure DNS, issue SSL certificates, send real email, or run destructive restore actions.
