# Roles And Permissions

Seeded roles:

- Founder Admin
- Founder Member
- Treasurer
- Secretary
- Auditor
- Loans Officer
- Investment Officer
- Read-Only Member

Privileged roles:

- Founder Admin
- Treasurer
- Secretary
- Auditor
- Loans Officer
- Investment Officer

Future-ready roles:

- Loans Officer
- Investment Officer

Milestone 1 status:

- Roles and member profiles are modeled and seedable.
- Real 2FA enforcement is implemented in Milestone 10 and can be bypassed only through the documented development setting.

Milestone 2 financial permissions:

- Founder Admin: full Milestone 2 ledger, account, audit, post, and reversal access.
- Treasurer: create drafts, post contribution/expense transactions, reverse posted transactions, and view member accounts.
- Auditor: read-only ledger, member account, and audit log access.
- Founder Member: view own ledger transactions and own member account only.
- Secretary: no financial modification permissions in Milestone 2.

Milestone 3 contribution permissions:

- Founder Admin: full contribution schedule access, including generation, payment recording, ledger linking, missed marking, waive/cancel, and reports.
- Treasurer: generate contribution schedules, record contribution payments, link posted ledger contributions, mark missed schedules, and view contribution reports.
- Auditor: read-only access to all contribution schedules, linked ledger transactions, and contribution reports.
- Founder Member: view own contribution schedules, own history, and own current-month status only.
- Secretary: read-only contribution summary/list access with no financial modification permissions.
- Loans Officer, Investment Officer, and Read-Only Member: no Milestone 3 write access.

Milestone 4 bank import and reconciliation permissions:

- Founder Admin: full bank account, CSV import, bank line matching, reconciliation, discrepancy override, lock, and unlock access.
- Treasurer: manage bank accounts, upload CSVs, import statement lines, match bank lines, create contribution payments from bank lines, ignore/duplicate bank lines, and prepare reconciliations.
- Auditor: read-only access to bank accounts, imports, statement lines, matching status, bank reports, and reconciliations.
- Founder Member: no access to raw bank imports, bank statement lines, bank accounts, or reconciliation pages.
- Secretary: no Milestone 4 financial modification permissions.
- Loans Officer, Investment Officer, and Read-Only Member: no Milestone 4 write access.

Milestone 5 monthly close permissions:

- Founder Admin: full monthly valuation access, including prepare, refresh, close, override checklist failures, reopen, cancel, reports, and all member snapshots.
- Treasurer: prepare and refresh monthly valuations, generate snapshots, review checklist items, mark clean valuations ready for review, and view close reports.
- Auditor: read-only access to valuations, checklists, snapshots, reports, and audit logs.
- Founder Member: view own closed monthly snapshots only.
- Secretary: no Milestone 5 financial modification permissions.
- Loans Officer, Investment Officer, and Read-Only Member: no Milestone 5 write access.

Milestone 6 member statement permissions:

- Founder Admin: full statement access, including generation, preview, PDF download, publish, void, regenerate, reports, and all audit history.
- Treasurer: generate statements from closed valuations, preview/download PDFs, publish statements, and view statement reports.
- Auditor: read-only access to all statement statuses, PDFs, and statement reports.
- Founder Member: view and download own published statements only.
- Secretary: no statement modification permissions in Milestone 6.
- Loans Officer, Investment Officer, and Read-Only Member: no Milestone 6 write access.

Milestone 7 withdrawal request permissions:

- Founder Admin: full withdrawal access, policy editing, estimate refresh, review, request-info, approval, rejection, admin cancellation, expiry attribution, payout-pending marker, reports, and audit history.
- Treasurer: view all withdrawal requests, mark submitted requests under review, set liquidity status, refresh estimates, and view/export withdrawal reports.
- Secretary: view all withdrawal requests and request more information while a request is under review.
- Auditor: read-only access to withdrawal requests, decision timelines, reports, and audit logs.
- Founder Member: create, submit, cancel, and view own withdrawal requests only.
- Loans Officer, Investment Officer, and Read-Only Member: no Milestone 7 write access.

Milestone 7 does not allow any role to execute withdrawal payments, post withdrawal ledger transactions, or redeem units.

Milestone 8 governance and document permissions:

- Founder Admin: full governance access, including upload, approval, superseding, archiving, acknowledgement generation, acknowledgement waiver, decision approval/rejection/implementation, meeting approval, scenario resolution, reports, and audit history.
- Treasurer: view governance documents/decisions/meetings/scenarios relevant to fund operations, create governance decisions and scenario tests, and view governance reports. Treasurer cannot approve constitution/policies, waive acknowledgements, approve meetings, or resolve scenarios.
- Secretary: upload draft documents, create draft meeting records, create governance decisions and scenario tests, generate acknowledgement records, and view governance reports. Secretary cannot approve final constitution/policies, waive acknowledgements, approve meetings, or resolve scenarios.
- Auditor: read-only access to governance documents, decisions, meetings, acknowledgements, scenario tests, reports, and audit logs.
- Founder Member: view member-visible current/approved documents, view approved/implemented decisions/minutes visible to members, complete own acknowledgement requirements, and view own acknowledgement history.
- Loans Officer, Investment Officer, and Read-Only Member: no Milestone 8 write access.

Milestone 8 does not allow any role to execute withdrawals, post withdrawal ledger transactions, redeem units, issue loans, make investments, or connect to live banking.

Milestone 9 controlled onboarding permissions:

- Founder Admin: full onboarding access, including invitation creation/send/cancel, application approval/rejection, application conversion, onboarding completion, membership policy editing, reports, and audit history.
- Secretary: create draft invitations when policy allows, view applications, request more information, manage checklist records, refresh onboarding status, and view onboarding reports. Secretary cannot send final invitations, approve/reject applications, convert members, or edit policy settings unless also Founder Admin.
- Treasurer: view application/onboarding summaries and source-of-funds status when membership policy allows. Treasurer cannot create/send/cancel invitations, approve/reject applications, convert members, or complete onboarding.
- Auditor: read-only access to invitations, applications, application decisions, onboarding checklists, reports, and audit logs.
- Founder Member: view only their own application/onboarding records if linked, and complete their own required governance acknowledgements.
- Applicant: access is limited to a valid invitation token and their own application/onboarding records after account creation.
- Loans Officer, Investment Officer, and Read-Only Member: no Milestone 9 write access.

Milestone 9 does not add public registration, real email delivery, automatic contribution schedule creation, ledger postings, unit redemption, loans, investments, or banking integrations.

Milestone 10 security permissions:

- Founder Admin: edit security policy, view security status, view login attempts and lockouts, reset another user's 2FA with a reason, and unlock users through management command.
- Privileged roles requiring 2FA when enforcement is active: Founder Admin, Treasurer, Auditor, Secretary, Loans Officer, and Investment Officer.
- Founder Member: manage their own optional 2FA and view their own login/security activity.
- Auditor: remains read-only; can view allowed financial/governance/bank records and protected downloads according to prior milestone rules, but cannot edit security policy or reset 2FA.
- Applicant: cannot access the internal dashboard without a member profile; application/onboarding access remains restricted to their own records.

Milestone 10 does not add withdrawal execution, bank transfers, payout disbursement, unit redemption, loan issuance, investments, dividend distributions, Open Banking, Direct Debit, live integrations, advanced analytics, or member notification workflows.

Milestone 14 investment permissions:

- Founder Admin: full investment access, including asset creation, transaction review/approval/posting/reversal, valuation approval/rejection, protected evidence downloads, reports, and policy editing.
- Treasurer: create/review transactions, prepare valuations, post transactions when policy gates pass, download permitted evidence, and view reports.
- Secretary: view governance-linked investment context where normal investment read access allows it; no posting or approval rights.
- Auditor: read-only access to investment assets, transactions, valuations, holdings, evidence, reports, and decision timelines.
- Founder Member: high-level approved investment summary only at `/my/investments/`.
- Applicant, Loans Officer, Investment Officer, and Read-Only Member: no Milestone 14 write access.

Milestone 14 does not add automated brokerage integrations, live market feeds, trading APIs, robo-advisory, tax reporting, member dividend distributions, loans, Open Banking, Direct Debit, automated bank payments, or advanced analytics.
