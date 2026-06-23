from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    Fund,
    MemberInvitation,
    NotificationEventLog,
    NotificationMessage,
    NotificationPreference,
    NotificationTemplate,
)
from fund.services import (
    create_member_invitation,
    create_notification_message,
    queue_created_notification,
    queue_notification_message,
    render_notification_template,
    retry_failed_notifications,
    send_member_invitation_placeholder,
    send_notification_message,
    send_queued_notifications,
)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SECURITY_DEVELOPMENT_2FA_BYPASS=True,
)
class Milestone17NotificationWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_milestone16_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.member2 = cls.User.objects.get(email="founder.member2@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m17@firstprincipalfund.local", "Auditor", "FPF-M17-A")

    @classmethod
    def _create_profile_user(cls, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = cls.User.objects.create_user(
            email=email,
            username=email.split("@")[0],
            password="Founders!2026",
            first_name=role_name,
            last_name="User",
        )
        MemberProfile.objects.create(
            user=user,
            membership_number=membership_number,
            role=role,
            status=MemberProfile.Status.ACTIVE,
            default_currency=cls.fund.base_currency,
            date_joined_fund=date.today(),
        )
        return user

    def test_template_seed_is_idempotent_and_safe_rendering_validates_context(self):
        first_count = NotificationTemplate.objects.count()
        call_command("seed_notification_templates", verbosity=0)
        self.assertEqual(NotificationTemplate.objects.count(), first_count)

        template = NotificationTemplate.objects.get(event_type="member_invitation", template_type=NotificationTemplate.TemplateType.EMAIL)
        rendered = render_notification_template(
            template,
            {"full_name": "Founder", "fund_name": "First Principal Fund", "invitation_url": "https://example.test/join"},
        )
        self.assertIn("Founder", rendered["body_text"])
        with self.assertRaises(ValidationError):
            render_notification_template(template, {"full_name": "Founder"})

    def test_queue_send_retry_and_duplicate_suppression_are_auditable(self):
        mail.outbox = []
        message = queue_created_notification(
            event_type="general_notice",
            recipient_user=self.member,
            context={"message": "Milestone 17 queue test."},
            actor=self.admin,
        )
        duplicate = queue_created_notification(
            event_type="general_notice",
            recipient_user=self.member,
            context={"message": "Milestone 17 queue test."},
            actor=self.admin,
        )

        self.assertEqual(message.status, NotificationMessage.Status.QUEUED)
        self.assertEqual(duplicate.status, NotificationMessage.Status.SKIPPED)
        sent = send_queued_notifications(actor=self.admin)
        self.assertTrue(any(item.pk == message.pk and item.status == NotificationMessage.Status.SENT for item in sent))
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(NotificationEventLog.objects.filter(status=NotificationEventLog.Status.SENT, message=message).exists())

        failed = create_notification_message(
            event_type="operations_warning",
            recipient_user=self.admin,
            context={"warning": "Test failure.", "operations_url": "https://example.test/operations"},
            actor=self.admin,
        )
        failed = queue_notification_message(failed, actor=self.admin)
        with patch("fund.services.EmailMultiAlternatives.send", side_effect=RuntimeError("email backend boom")):
            failed = send_notification_message(failed, actor=self.admin)
        self.assertEqual(failed.status, NotificationMessage.Status.FAILED)

        retried = retry_failed_notifications(actor=self.admin)
        self.assertTrue(any(item.pk == failed.pk and item.status == NotificationMessage.Status.SENT for item in retried))
        self.assertTrue(AuditLog.objects.filter(action="notification retried", object_id=str(failed.pk)).exists())

    def test_notification_permissions_and_member_scoping(self):
        message = queue_created_notification(
            event_type="general_notice",
            recipient_user=self.member,
            context={"message": "Member scoped notification."},
            actor=self.admin,
        )

        self.client.force_login(self.admin)
        admin_routes = [
            reverse("notification_dashboard"),
            reverse("notification_outbox_list"),
            reverse("notification_outbox_detail", args=[message.pk]),
            reverse("notification_template_list"),
            reverse("notification_policy"),
            reverse("notification_event_list"),
            reverse("notification_reports"),
        ]
        for route in admin_routes:
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200, route)

        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse("notification_dashboard")).status_code, 200)
        self.assertEqual(self.client.post(reverse("notification_outbox_send", args=[message.pk]), {}).status_code, 403)

        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("notification_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("my_notifications")).status_code, 200)
        self.assertContains(self.client.get(reverse("my_notifications")), "Member scoped notification.")

        self.client.force_login(self.member2)
        response = self.client.get(reverse("my_notifications"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Member scoped notification.")

    def test_preferences_can_skip_member_notification_without_affecting_security_events(self):
        NotificationPreference.objects.create(user=self.member, event_type="general_notice", email_enabled=False)

        skipped = queue_created_notification(
            event_type="general_notice",
            recipient_user=self.member,
            context={"message": "Should be skipped."},
            actor=self.admin,
        )
        security = queue_created_notification(
            event_type="account_security",
            recipient_user=self.member,
            context={"security_url": "https://example.test/security"},
            actor=self.admin,
        )

        self.assertEqual(skipped.status, NotificationMessage.Status.SKIPPED)
        self.assertEqual(security.status, NotificationMessage.Status.QUEUED)

    def test_notification_failure_does_not_rollback_invitation_send(self):
        invitation = create_member_invitation(
            email="m17.invitee@example.test",
            full_name="Milestone Seventeen Invitee",
            invited_by=self.admin,
            fund=self.fund,
            expires_at=timezone.now() + timedelta(days=7),
        )

        with patch("fund.services.create_notification_message", side_effect=RuntimeError("notification failure")):
            sent = send_member_invitation_placeholder(invitation, self.admin)

        self.assertEqual(sent.status, MemberInvitation.Status.SENT)
        self.assertTrue(NotificationEventLog.objects.filter(event_type="member_invitation", status=NotificationEventLog.Status.FAILED).exists())

    def test_commands_and_reports(self):
        seed_out = StringIO()
        call_command("seed_milestone17_demo", stdout=seed_out, verbosity=0)
        self.assertIn("Milestone 17", seed_out.getvalue())

        status_out = StringIO()
        call_command("notification_status", stdout=status_out)
        self.assertIn("Email backend:", status_out.getvalue())

        due_out = StringIO()
        call_command("generate_due_reminders", "--as-of", str(timezone.localdate()), stdout=due_out)
        self.assertIn("reminder notification", due_out.getvalue())

        send_out = StringIO()
        call_command("send_queued_notifications", "--limit", "25", stdout=send_out)
        self.assertIn("Processed", send_out.getvalue())

        retry_out = StringIO()
        call_command("retry_failed_notifications", "--limit", "25", stdout=retry_out)
        self.assertIn("Retried", retry_out.getvalue())

        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.client.force_login(self.admin)
        response = self.client.get(reverse("notification_reports") + "?report=outbox&format=csv")
        self.assertEqual(response.status_code, 200, response.get("Location", ""))
        self.assertIn("text/csv", response["Content-Type"])
        self.assertTrue(AuditLog.objects.filter(action="notification report exported").exists())
