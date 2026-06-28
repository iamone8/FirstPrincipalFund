# Critical Readiness Blocker Closure

Milestone 29 adds the local readiness blocker closure and staging go/no-go approval layer. It does not deploy First Principal Fund, provision a VPS, change DNS, issue SSL certificates, expose external users, or mutate financial source records.

Staging go/no-go is an internal readiness decision only. Accepted risks are not proof of security, compliance, accounting correctness, legal readiness, tax correctness, or investment suitability. Do not invite external users until a later real staging deployment and security validation milestone is complete. Do not commit real secrets.

## Known Blockers

The closure workflow recognises these current readiness blocker references:

- `FPF-READY-INTEGRITY-CRITICAL`
- `FPF-READY-OPERATIONAL-SIGNOFF`
- `FPF-READY-PREFLIGHT-CRITICAL-ITEMS`
- `FPF-READY-PREFLIGHT-FAILED`
- `FPF-READY-PREFLIGHT-SMTP`
- `FPF-READY-SIM-ARCHIVE`
- `FPF-READY-SIM-CRITICAL-CHECKS`
- `FPF-READY-SIM-FAILED`
- `FPF-READY-SIM-GO-NOGO`
- `FPF-READY-STAGE-CRITICAL-STEPS`
- `FPF-READY-STAGE-FAILED`

## Classification

Each open critical or high blocker is classified as one of:

- `must_resolve`
- `may_accept_with_reason`
- `may_defer_until_real_staging`
- `not_applicable_for_local_staging`
- `already_resolved_by_latest_evidence`

Critical blockers default to `must_resolve` unless the blocker is clearly local-only or future-real-staging-only. Real defects should remain open until fixed through the owning controlled workflow.

## Handling Rules

Resolving a blocker requires evidence or a clear scan result. The workflow records the actor, timestamp, reason, and evidence reference.

Accepting a risk requires a reason and expiry. Local-only examples include missing real SMTP sandbox credentials, future VPS-only reverse proxy validation, or production environment variables that cannot exist in local development.

Deferring a blocker requires a reason and a target milestone. Deferral is appropriate only where the blocker belongs to a future real staging/cloud milestone.

Marking not applicable requires a reason. It should be used only when the blocker is outside local staging readiness.

No closure action repairs source records automatically, mutates posted ledger transactions, rewrites closed monthly valuations, rewrites published statements, or changes protected evidence history.

## Specific Handling Notes

Integrity blockers link to the latest integrity/remediation evidence. Demo or local-pilot artefacts may be accepted or marked not applicable with a reason; real data defects should remain open.

Operational sign-off blockers should link to the latest remediation or operational sign-off evidence. Founder Admin may complete local staging sign-off evidence; Auditor remains read-only.

Production preflight blockers distinguish must-fix configuration defects from expected local-only failures. Missing real staging secrets, SMTP sandbox credentials, and reverse proxy validation can be accepted temporarily only with expiry and conditions.

Production simulation blockers should be resolved by archive generation, simulation evidence, and local go/no-go decisions where available. Future VPS/cloud checks may be accepted or deferred with conditions.

Staging dry-run blockers should be resolved where local source handoff or artefact evidence exists. Steps requiring real infrastructure can be deferred to the real staging milestone.

Backup/restore and protected media blockers remain evidence requirements. The closure workflow records readiness evidence only; it does not run destructive restore or cleanup actions.

## Commands

```powershell
python manage.py seed_milestone29_demo
python manage.py readiness_blocker_detail --format text
python manage.py readiness_blocker_detail --format json
python manage.py create_readiness_closure_plan --seed-items --format json
python manage.py execute_readiness_closure_plan --plan PLAN-... --auto-accept-local-only --format json
python manage.py rerun_readiness_gate --generate-pack --format json
python manage.py create_readiness_go_no_go --scope staging_readiness_only --conditional --format json
python manage.py readiness_closure_status
```

`execute_readiness_closure_plan` is conservative by default. It only auto-accepts blockers classified as local-only or future-real-staging-only when `--auto-accept-local-only` is supplied.

## Routes

- `/readiness-closure/`
- `/readiness-closure/plans/`
- `/readiness-closure/plans/new/`
- `/readiness-closure/go-no-go/`
- `/readiness-closure/reports/`
- `/readiness-closure/runbook/`

Founder Admin can manage the workflow. Treasurer, Secretary, and Auditor can view. Auditor remains read-only. Members and applicants cannot access readiness closure pages.

## Reports

CSV reports cover closure plans, closure items, accepted risks, deferred blockers, resolved blockers, go/no-go approvals, and immutable closure decisions. Report exports create audit logs.

## Evidence Archive

The protected blocker-closure ZIP includes:

- `README.txt`
- `manifest.json`
- `blocker_closure_plan.json`
- `blocker_closure_items.csv`
- `blocker_before_after_summary.csv`
- `accepted_risks.csv`
- `deferred_blockers.csv`
- `resolved_blockers.csv`
- `production_preflight_closure_summary.csv`
- `production_simulation_closure_summary.csv`
- `staging_dry_run_closure_summary.csv`
- `integrity_closure_summary.csv`
- `operational_signoff_summary.csv`
- `readiness_gate_before_after.json`
- `readiness_pack_summary.json`
- `go_no_go_approval_summary.json`
- `command_outputs.txt`
- `docs_index.txt`

The archive excludes `.env`, `.env.production`, `.env.staging`, database dumps, protected media contents, backups, exports, generated ZIP archives, dependency caches, secrets, and member-sensitive records. Downloads are protected through the app.

## Manual Workflow

1. Run `staging_readiness_scan` or `seed_milestone29_demo` in local development.
2. Open `/readiness-closure/`.
3. Create a closure plan or open the seeded plan.
4. Seed closure items from current critical/high blockers.
5. Review each blocker detail, classification, evidence, and recommended action.
6. Resolve, accept risk, defer, or mark not applicable with reasons.
7. Move the plan to review and approve it only after critical blockers are resolved or validly accepted.
8. Regenerate the readiness pack and blocker closure archive.
9. Create, submit, and approve or conditionally approve the readiness go/no-go record.

## Limitations

This milestone closes local readiness blockers only. Real staging VPS/cloud deployment, external SMTP setup, DNS, SSL, monitored infrastructure backup validation, external user access, and real security validation remain future work.

## Milestone 30 Staging Activation Layer

Milestone 30 consumes the closure evidence and records staging activation rehearsals under `/staging-activation/`. Run:

```powershell
python manage.py seed_milestone30_demo --generate-archive
python manage.py staging_activation_status
```

The staging activation approval is still internal readiness evidence only. It does not deploy production, enable external users, or prove security/legal/tax/accounting readiness.
