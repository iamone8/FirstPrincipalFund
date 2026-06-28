# Future Roadmap

Completed through Milestone 30:

- Django/NobleUI project foundation.
- PostgreSQL Docker development setup with SQLite smoke-test fallback.
- Immutable ledger, member accounts, unit issuance, and audit logs.
- Contribution schedules, contribution payment workflow, missed/partial/paid tracking, and basic CSV reports.
- Bank CSV import, duplicate detection, manual bank-line matching, bank-line-driven contribution posting, and reconciliation foundation.
- Monthly valuation, official month-end unit price, member snapshots, close checklist, close/reopen controls, and monthly close reports.
- Member statements, withdrawal request approval, controlled withdrawal execution, governance/document evidence, onboarding, security hardening, backup/export operations, historical Phase 1 readiness tooling, manual investment tracking, investment allocation/risk controls, portfolio performance reporting from approved internal data only, notification/email workflow foundation, manual/off-system loan module foundation, loan arrears/guarantor exposure/restructure/write-off control foundation, member distribution/profit allocation recording foundation, tax-supporting accountant/auditor/member export pack foundation, read-only Data Quality and Integrity Center, Integrity Remediation/Operational Sign-Off Center, Phase 2 branding polish, Acceptance Center, clean pilot dataset tooling, route permission checks, operational runbooks, login video polish, permission-aware global search/navigation, clickable metric cards, theme settings, closed-valuation dashboard NAV data, local Production Simulation/Pilot Sign-Off Pack tooling, production deployment hardening readiness, local staging deployment dry run, GitHub source handoff validation, staging readiness blocker-resolution/clean source handoff pack, critical readiness blocker closure with internal staging go/no-go approval, and real staging VPS rehearsal/activation records without production deployment.

Recommended order after Milestone 30:

1. Staging security validation, SMTP sandbox validation, reverse proxy validation, and restore-test evidence capture before any external pilot users.
2. Controlled real staging deployment execution only after explicit staging infrastructure details exist and remaining accepted risks are resolved or reapproved.
3. Refine acceptance evidence indexing/search, pilot sign-off reporting, route coverage, and runbook completeness, without automated repairs or destructive cleanup.
4. Refine tax-supporting export quality checks, accountant review workflow, and evidence-index policy controls, without tax advice or filing.
5. Refine distribution policy terminology and governance labels if the fund needs a legally reviewed "dividend" label, without tax or legal advice.
6. Optional loan policy refinements such as approved penalty schedules, richer arrears ageing dashboards, or manual collections evidence, without automated collections or external enforcement.

The old `/phase1/` page is no longer an active workflow. It returns HTTP 410 and is replaced by Integrity Center, Remediation Center, Operational Sign-Off, Operations Runbooks, and Acceptance Center.
## After Milestone 27

Milestone 27 prepares GitHub source handoff and local staging deployment dry-run evidence. Later options include a real staging VPS deployment milestone, staging security validation, staged user acceptance testing, and production launch readiness. Those later milestones should still avoid automated financial actions, payment APIs, live bank integrations, tax advice, investment advice, and AI decision-making unless explicitly approved.

## After Milestone 28

Milestone 28 closes the local staging readiness blocker-resolution and clean source handoff layer. Future deployment work should start from the protected readiness pack and remain separate from real infrastructure provisioning until explicitly scoped.

## After Milestone 29

Milestone 29 closes or formally accepts local readiness blockers and adds the internal staging go/no-go approval workflow. A later milestone may perform a real staging/VPS deployment rehearsal, but it should treat accepted risks as conditions requiring validation, not as proof of security, legal, tax, accounting, or investment readiness.

## After Milestone 30

Milestone 30 records real staging VPS rehearsal and activation evidence without deploying production or allowing external users. Future work should validate real staging security, SMTP sandbox, reverse proxy, backup/restore monitoring, and external access controls before any pilot users are invited.
