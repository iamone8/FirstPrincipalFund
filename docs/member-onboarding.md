# Member Onboarding

Milestone 9 adds controlled, invite-only onboarding for First Principal Fund.

There is no public registration flow. New applicants must receive a valid invitation token from the fund before they can create an application.

## Workflow

1. Founder Admin creates an invitation at `/members/invitations/new/`.
2. Founder Admin marks the invitation sent and copies the `/join/<token>/` link.
3. The applicant opens the link, creates an account, and completes application details.
4. The applicant submits the application.
5. Admin/Secretary/Auditor can view the application according to role permissions.
6. Secretary can request more information.
7. Founder Admin approves or rejects the application.
8. Approved applications can be converted to a member profile and member account.
9. Required governance acknowledgements are assigned from current policy documents.
10. The onboarding checklist tracks readiness before the profile becomes active.

## Application Decisions

Every application status transition creates an immutable `ApplicationDecision` record. These decisions provide the timeline for submission, information requests, approval, rejection, withdrawal, and conversion.

Application approval does not create contribution schedules, ledger transactions, unit transactions, withdrawals, or bank payments.

## Required Documents

Required acknowledgements are based on the current membership policy settings:

- member agreement
- constitution
- withdrawal policy

Only current governance documents with `requires_acknowledgement=True` are assigned.

## Onboarding Checklist

The checklist tracks:

- user account created
- profile completed
- source of funds provided
- member account created
- required documents assigned
- required documents acknowledged
- initial contribution schedule created
- admin review completed

Onboarding cannot be completed until required checks pass. Founder Admin can complete with an override reason if blockers remain.

## Commands

```powershell
docker compose exec web python manage.py seed_milestone9_demo
docker compose exec web python manage.py expire_member_invitations --as-of 2026-06-30
docker compose exec web python manage.py refresh_onboarding_checklists
```

## Reports

CSV exports are available at `/members/onboarding/reports/`:

- invitations
- applications
- application decisions
- onboarding checklists
- members not fully onboarded
- source-of-funds status

## Boundaries

Milestone 9 intentionally does not implement public registration, real email delivery, automatic contribution schedule creation, ledger postings, withdrawal execution, unit redemption, loans, investments, live bank integrations, tax reporting, or advanced analytics.

Recommended Milestone 10 scope: member communications and notification workflow, including email templates/placeholders, secure resend/renew invitation actions, and operational reminders without adding financial execution.
