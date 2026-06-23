# Integrity Remediation And Operational Sign-Off

Milestone 23 adds an operational remediation layer around the read-only Integrity Center.

The Remediation Center does not automatically fix financial records. It does not mutate posted ledger transactions, rewrite closed monthly valuations, rewrite published statements, alter withdrawal/loan/investment/distribution records, or perform destructive cleanup. Actual corrections must still be completed through the owning module workflow, such as ledger reversal, withdrawal reversal, statement regeneration, governance acknowledgement, backup verification, or loan/distribution correction workflows.

Sign-off means operational acceptance of the recorded remediation evidence. It is not proof that legal, tax, investment, or accounting treatment is correct. Accepted risk is an administrative/governance record, not proof that the data is correct.

## Pages

- `/remediation/` - dashboard for plans, overdue tasks, expired exceptions, and readiness gate status.
- `/remediation/plans/` - remediation plan register.
- `/remediation/plans/new/` - create a plan.
- `/remediation/plans/<id>/` - plan detail, linked issues, tasks, evidence, reviews, and decision timeline.
- `/remediation/exceptions/` - accepted risk, deferral, waiver, and exception register.
- `/remediation/signoff/` - operational sign-off checklist register.
- `/remediation/policy/` - Founder Admin remediation policy settings.
- `/remediation/reports/` - CSV exports.

## Workflow

1. Run or review Integrity Center checks.
2. Create a remediation plan and link one or more integrity issues.
3. Add tasks that reference the correct source workflow rather than editing source records directly.
4. Upload evidence as a file or source workflow reference.
5. Verify or reject evidence.
6. Request and approve reviews where policy requires review.
7. Mark the plan ready for review.
8. Sign off the plan. Linked issues are not resolved automatically unless the explicit controlled option is used.
9. Use exceptions only for accepted risk, deferral, false positive, temporary waiver, or governance exception records.
10. Run the pre-live readiness gate before pilot or production simulation sign-off.

## Permissions

- Founder Admin has full access, can edit policy, approve/sign off critical plans, create/revoke exceptions, sign off operational checklists, and export reports.
- Treasurer can manage finance remediation where policy allows, upload/verify evidence, and manage finance tasks.
- Secretary can manage governance/onboarding remediation where policy allows.
- Loans Officer and Investment Officer can manage remediation for their relevant issue categories.
- Auditor has read-only access to plans, evidence metadata, exceptions, sign-off checklists, policy, reports, and timelines. Auditor can download remediation evidence but cannot create, approve, sign off, or revoke.
- Ordinary members cannot access the internal Remediation Center.

## Policy

`RemediationPolicySetting` controls:

- whether high/critical issues require remediation plans
- evidence requirements
- reviewer and Founder Admin sign-off requirements
- critical governance-decision requirements
- accepted-risk and deferred-issue expiry windows
- SLA days for critical, high, and warning issues
- pre-live sign-off blockers
- latest integrity run and verified backup requirements
- notification hooks for overdue remediation and expired exceptions

Policy changes create audit logs and do not mutate source data.

## Evidence

Evidence records may include an uploaded file, a source workflow reference, a URL, notes, and a SHA-256 file hash.

Evidence files use the protected route:

```text
/remediation/evidence/<id>/download/
```

Files are not intended to be shared through public media URLs. Downloads create audit logs.

## Exceptions

Exceptions support:

- accepted risk
- deferred resolution
- false positive
- temporary waiver
- governance exception

Accepted risk and deferral records require a reason and expiry where policy requires it. Critical exceptions require Founder Admin permission and governance linkage where policy requires it. Expired and revoked exceptions remain historically visible.

## SLA And Ageing

`refresh_remediation_slas` updates operational SLA fields on integrity issues:

- `within_sla`
- `due_soon`
- `overdue`
- `expired_exception`
- `deferred_overdue`

This does not repair source records. It only updates remediation tracking fields and reports/dashboard state.

## Operational Sign-Off

The pre-live readiness gate creates or refreshes an `OperationalSignoffChecklist` with items for:

- recent full integrity run
- open critical/high integrity issues
- expired exceptions
- overdue deferred issues
- overdue remediation tasks
- verified database/media backups
- privileged 2FA
- governance acknowledgements
- month-close checklist consistency
- reporting export failures
- notification failures
- Phase 1 readiness blockers

Critical/high failed items may block Founder Admin sign-off according to policy. Sign-off does not mutate source records.

## Commands

```powershell
python manage.py seed_milestone23_demo
python manage.py refresh_remediation_slas
python manage.py refresh_remediation_slas --fund "First Principal Fund" --notify
python manage.py expire_remediation_exceptions
python manage.py expire_remediation_exceptions --as-of 2026-06-30 --notify
python manage.py run_pre_live_readiness_gate
python manage.py run_pre_live_readiness_gate --format json
python manage.py run_pre_live_readiness_gate --fail-on-blocker
python manage.py remediation_status
```

Docker equivalents:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_milestone23_demo
docker compose exec web python manage.py refresh_remediation_slas
docker compose exec web python manage.py expire_remediation_exceptions
docker compose exec web python manage.py run_pre_live_readiness_gate --format json
docker compose exec web python manage.py remediation_status
docker compose exec web python manage.py test fund.tests_milestone23
```

## Reports

CSV reports include:

- remediation plan register
- remediation task register
- remediation evidence register
- remediation review register
- remediation exception register
- overdue remediation report
- operational sign-off checklist report
- remediation decision timeline

Report exports create audit logs. Members cannot export remediation reports. Auditor exports are read-only.

## Limitations

Milestone 23 does not implement automated repair, destructive cleanup, automatic ledger correction, automatic statement rewriting, source-data mutation, external accounting integrations, tax filing, tax advice, investment advice, AI decisions, or production deployment changes.

Recommended next refinements are richer remediation dashboards, more configurable readiness gate items, evidence indexing/search, and periodic exception review workflows.
