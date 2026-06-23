# Production Simulation And Local Pilot Sign-Off

Milestone 25(b) adds a local-only production simulation and pilot sign-off pack. It records readiness evidence, protected evidence archives, sign-off packs, and internal go/no-go decisions. It does not deploy servers, provision DNS/SSL, send payments, repair data, or mutate financial source records.

## Key Routes

- `/production-simulation/`
- `/production-simulation/runs/`
- `/production-simulation/checks/`
- `/production-simulation/signoff-packs/`
- `/production-simulation/go-no-go/`
- `/production-simulation/policy/`
- `/production-simulation/reports/`

Founder Admin can manage runs, policy, archives, and go/no-go decisions. Treasurer and Secretary can view and participate in assigned sign-off packs. Auditor can view records read-only. Members and applicants cannot access the center.

## Commands

```powershell
docker compose exec web python manage.py seed_milestone25b_demo
docker compose exec web python manage.py seed_production_simulation_packs
docker compose exec web python manage.py run_production_simulation
docker compose exec web python manage.py generate_simulation_archive
docker compose exec web python manage.py go_no_go_check
docker compose exec web python manage.py production_simulation_status
```

## Evidence Archive

The generated ZIP uses a protected media path and must be downloaded through `/production-simulation/archives/<id>/download/`. It includes:

- `README.txt`
- `manifest.json`
- `simulation_run_summary.json`
- `simulation_checks.csv`
- `route_matrix.csv`
- `acceptance_packs.csv`
- `integrity_summary.csv`
- `backup_restore_summary.csv`
- `pilot_signoff_packs.csv`
- `pilot_signoff_items.csv`
- `go_no_go_decisions.csv`
- `production_preflight_summary.csv`
- `production_preflight_items.csv`
- `command_outputs.txt`

Sensitive raw evidence files are excluded by default. The archive is readiness evidence only, not legal, tax, accounting, security, or investment advice.

## Manual Workflow

1. Seed demo data and pilot packs.
2. Open `/production-simulation/`.
3. Create or open a simulation run.
4. Run the simulation checks.
5. Review failed and warning checks.
6. Mark role-based sign-off items passed, failed, or waived with reasons.
7. Sign off the pack only after blockers are handled.
8. Generate the evidence archive.
9. Create a go/no-go decision from the simulation run.
10. Submit and approve go, approve conditional go, or reject no-go.

Go/no-go records are internal readiness decisions only. They do not trigger deployment or payment workflows.

Milestone 26 adds a deployment-preflight simulation check for new runs. It reads the latest Production Preflight record and includes the status in the simulation evidence archive. It does not run deployment checks automatically and does not make old simulation records invalid.

## Safety Boundaries

- Simulation checks are read-only against financial source data.
- The workflow does not mutate posted ledger transactions.
- The workflow does not rewrite closed monthly valuations or published statements.
- Evidence upload/archive generation does not repair data.
- Members cannot access internal simulation records.
- Auditor remains read-only.
- Notification failures must not rollback simulation or sign-off actions.
## Milestone 27 Staging Integration

Production Simulation now includes the latest staging deployment dry-run status as a readiness check and can include staging dry-run summaries in the simulation evidence archive. This does not deploy the app and does not make old simulation records invalid.

Before any real staging rehearsal, run:

```powershell
python manage.py staging_deployment_dry_run --profile "Local Staging Dry Run" --generate-archive
python manage.py production_simulation_status
```

Go/no-go decisions remain internal readiness records, not deployment approvals.

## Milestone 28 Staging Readiness Integration

Staging Readiness consumes production simulation status as one blocker source. Run:

```powershell
python manage.py staging_readiness_scan
python manage.py generate_staging_readiness_pack --generate-archive
```

The readiness layer records blockers and accepted risks only. It does not deploy or mutate financial source records.

## Milestone 29 Readiness Closure Integration

Production simulation blockers feed the Readiness Closure Center. Use it to resolve evidence-archive and local go/no-go blockers, accept or defer future-real-staging-only blockers with conditions, and generate the protected closure evidence archive.

```powershell
python manage.py readiness_blocker_detail --format text
python manage.py create_readiness_closure_plan --seed-items
python manage.py execute_readiness_closure_plan --plan PLAN-... --auto-accept-local-only
python manage.py create_readiness_go_no_go --scope staging_readiness_only --conditional
```

The go/no-go approval is internal readiness approval only. It does not deploy the app, send payments, invite external users, or prove security, tax, legal, accounting, or investment readiness.
