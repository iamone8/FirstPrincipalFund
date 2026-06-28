# Staging Readiness Blocker Resolution

Milestone 28 adds a local staging readiness layer on top of the Milestone 27 staging dry run. It does not deploy First Principal Fund, provision servers, change DNS, issue certificates, expose external users, or mutate financial source records.

## Purpose

The Staging Readiness Center records source handoff snapshots, readiness blockers, accepted risks, large static asset handling decisions, and protected evidence packs before a later real staging deployment.

Sign-off means internal operational readiness only. It is not legal, tax, accounting, security, or investment advice.

## Commands

```powershell
python manage.py seed_milestone28_demo
python manage.py source_handoff_snapshot --format text
python manage.py staging_readiness_scan --format text --fail-on-critical
python manage.py large_static_asset_decision --decision keep_in_git --format text
python manage.py generate_staging_readiness_pack --generate-archive --format text
python manage.py staging_readiness_gate --fail-on-critical --format text
python manage.py staging_readiness_status
```

The commands create operational readiness records only. They do not mutate posted ledger transactions, closed valuations, published statements, protected media contents, backups, exports, or member financial records.

## Large Login Video Decision

`static/videos/login_background.mp4` is intentionally checked as a large static asset. Milestone 28 records the decision only. Accepted decision values are:

- `keep_in_git`
- `compress_before_staging`
- `move_to_lfs_later`
- `move_to_deployment_storage_later`
- `external_storage_future_decision`

The app does not compress, upload, remove, or enable Git LFS in this milestone.

## Protected Archive

Generated readiness packs are protected downloads under `/staging-readiness/packs/<id>/archive/download/`.

The ZIP includes:

- `README.txt`
- `manifest.json`
- `source_handoff_snapshot.json`
- `forbidden_tracked_files.csv`
- `large_static_asset_decision.json`
- `staging_readiness_blockers.csv`
- `resolved_blockers.csv`
- `accepted_risks.csv`
- `production_preflight_summary.csv`
- `production_simulation_summary.csv`
- `staging_dry_run_summary.csv`
- `backup_restore_summary.csv`
- `integrity_remediation_summary.csv`
- `signoff_pack_summary.csv`
- `readiness_gate_result.json`
- `command_outputs.txt`
- `docs_index.txt`

The archive excludes `.env`, `.env.production`, `.env.staging`, databases, protected media contents, backups, exports, ZIP archives, dependency caches, and member-sensitive data by default.

## Routes

- `/staging-readiness/`
- `/staging-readiness/blockers/`
- `/staging-readiness/source-handoff/`
- `/staging-readiness/packs/`
- `/staging-readiness/reports/`
- `/staging-readiness/runbook/`
- `/readiness-closure/`

Founder Admin can manage. Treasurer, Secretary, and Auditor can view. Auditor remains read-only. Members and applicants cannot access.

## Milestone 29 Closure Layer

Milestone 29 adds the Readiness Closure Center on top of these blocker records. Use it to classify critical/high blockers, create closure plans, record resolved blockers, accept local-only risks with reason and expiry, defer real-staging-only blockers, regenerate readiness packs, and record the internal staging go/no-go decision.

Run:

```powershell
python manage.py readiness_blocker_detail --format text
python manage.py create_readiness_closure_plan --seed-items
python manage.py execute_readiness_closure_plan --plan PLAN-... --auto-accept-local-only
python manage.py rerun_readiness_gate --generate-pack
python manage.py create_readiness_go_no_go --scope staging_readiness_only --conditional
```

Accepted risks are readiness evidence only. They do not prove security, compliance, accounting correctness, legal readiness, tax correctness, or investment suitability. Real staging/VPS deployment remains a later milestone.

## Limitations

This milestone does not perform real staging deployment, source cleanup, Git history rewriting, asset compression, Git LFS setup, external storage upload, destructive cleanup, or automatic repairs. Fixes must happen through the relevant controlled workflow. Milestone 29 closure records do not deploy anything or mutate financial source records.

## Milestone 30 Staging Activation Layer

After blocker resolution and readiness closure, use `/staging-activation/` to record plan-only/local staging VPS rehearsal evidence:

```powershell
python manage.py seed_milestone30_demo --generate-archive
python manage.py staging_deployment_rehearsal --generate-archive
python manage.py staging_remote_preflight
python manage.py staging_smoke_test --base-url http://localhost:8000
python manage.py staging_backup_restore_drill
python manage.py create_staging_activation_approval --conditional
```

Real secrets, databases, protected media contents, backups, exports, and member-sensitive data remain excluded.
