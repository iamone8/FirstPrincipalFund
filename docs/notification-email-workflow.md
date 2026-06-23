# Notification and Email Workflow

Milestone 17 adds a local-first notification foundation. It queues email/in-app/system messages, records immutable delivery event logs, supports member preferences, and uses Django email backends for development delivery.

## Development Email

No real SMTP provider is required.

Recommended local defaults:

```env
APP_BASE_URL=http://localhost:8000
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=no-reply@firstprincipalfund.local
SERVER_EMAIL=no-reply@firstprincipalfund.local
```

Optional file backend:

```env
EMAIL_BACKEND=django.core.mail.backends.filebased.EmailBackend
EMAIL_FILE_PATH=sent_emails
```

Docker Compose passes these settings into the `web` container and stores file-based email output in the `sent_email_data` volume.

## Commands

Seed default templates:

```powershell
docker compose exec web python manage.py seed_notification_templates
```

Seed demo notification data:

```powershell
docker compose exec web python manage.py seed_milestone17_demo
```

Send queued messages:

```powershell
docker compose exec web python manage.py send_queued_notifications --limit 100
```

Retry failed messages:

```powershell
docker compose exec web python manage.py retry_failed_notifications --limit 100
```

Generate due reminders:

```powershell
docker compose exec web python manage.py generate_due_reminders --as-of 2026-06-20
```

Show queue/backend status:

```powershell
docker compose exec web python manage.py notification_status
```

## Pages

Staff/admin pages:

- `/notifications/`
- `/notifications/outbox/`
- `/notifications/templates/`
- `/notifications/policy/`
- `/notifications/events/`
- `/notifications/reports/`

Member pages:

- `/my/notifications/`
- `/my/notification-preferences/`

## Permissions

- Founder Admin can manage templates, policy, send/retry/cancel messages, and export reports.
- Treasurer, Secretary, and Auditor can view notification administration.
- Auditor remains read-only.
- Members can only view their own notifications and preferences.

## Safety Rules

- Financial workflows call notification helpers through a non-blocking wrapper.
- Notification failure records a failed event log but does not roll back the source workflow.
- Emails link to secure app pages and do not attach statement PDFs, evidence files, bank records, or private member data.
- Duplicate suppression prevents repeated messages for the same event, recipient, and related object within the configured policy window.
- Failed messages are corrected through retry/cancel actions and audit logs, not by editing delivery history.
