# Governance And Documents

Milestone 8 adds governance evidence, document versioning, member acknowledgements, meeting records, decisions, and scenario testing. It does not execute withdrawals, redeem units, post financial transactions, issue loans, make investments, or connect to live banking.

## Document Versioning

Governance documents are stored as `GovernanceDocument` records with a file hash, status, version, visibility, and acknowledgement settings.

Document types include constitution, withdrawal policy, member agreement, contribution policy, bank reconciliation policy, monthly close policy, statement policy, code of conduct, meeting minutes, resolutions, risk policy, privacy policy, and other.

Only one current document per type is allowed, except meeting minutes and resolutions. When a new current version is approved, the previous current document of that type is marked superseded and audit logged. Current, approved, superseded, and archived documents cannot be silently overwritten.

## Member Acknowledgements

Documents can require acknowledgement. Acknowledgement generation creates one `DocumentAcknowledgement` per active member. Members can acknowledge only their own pending or overdue records.

Acknowledgements store:

- timestamp
- acknowledgement text
- IP address when available
- user agent when available
- due date

Founder Admin can waive an acknowledgement with a reason. Pending acknowledgements can be marked overdue by command.

## Governance Decisions

`GovernanceDecision` records explain why governance and override actions happened. They are evidence records, not ledger records.

Approved, rejected, implemented, superseded, or cancelled decisions cannot be silently edited. Later corrections should be handled by a new decision or amendment note in a future milestone.

## Meetings

`MeetingRecord` stores meeting type, date, platform/location, attendees, agenda, minutes, decisions summary, linked documents, and linked decisions. Approved meeting records are protected from silent edits.

## Scenario Testing

`ScenarioTest` records exercise constitution and policy rules before real disputes occur. High and critical open gaps appear on governance dashboards.

Scenario templates can be seeded idempotently for missed payments, withdrawals, member death/incapacity, new members, fund loss/profit, bank differences, statement errors, month reopen, and related rule tests.

## Commands

Seed demo governance data:

```powershell
docker compose exec web python manage.py seed_milestone8_demo
```

Seed only scenario templates:

```powershell
docker compose exec web python manage.py seed_governance_scenarios
```

Mark overdue acknowledgements:

```powershell
docker compose exec web python manage.py mark_overdue_acknowledgements --as-of 2026-06-30
```

## Manual Workflow

1. Log in as Founder Admin.
2. Open `/governance/`.
3. Upload a document at `/governance/documents/upload/`.
4. Approve it from the document detail page.
5. Upload and approve a newer version to supersede the old current version.
6. Generate acknowledgements for a document that requires acknowledgement.
7. Log in as a member and open `/my/acknowledgements/`.
8. Acknowledge the member agreement.
9. Create and approve a governance decision.
10. Create and approve meeting minutes.
11. Seed scenario templates and resolve a scenario test.

## Permissions

- Founder Admin: full access, approval, superseding, archiving, waiver, decision implementation, meeting approval, scenario resolution.
- Treasurer: view governance records and create decisions/scenario tests, but cannot approve final governance actions.
- Secretary: upload draft documents, create draft meetings, create decisions/scenarios, and generate acknowledgements, but cannot approve final governance actions.
- Auditor: read-only access.
- Founder Member: view member-visible documents and acknowledge own required records only.

## Not Implemented Yet

Milestone 8 does not include actual withdrawal execution, bank transfers, payout disbursement, unit redemption, loan issuance, investments, dividend distributions, tax reporting, Open Banking, Direct Debit, live bank integrations, or advanced analytics.
