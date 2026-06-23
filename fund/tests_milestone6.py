import shutil
import tempfile
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import AuditLog, Fund, MemberMonthlyStatement, MonthlyValuation
from fund.services import (
    close_month,
    generate_monthly_contribution_schedules,
    generate_statement_for_member_snapshot,
    generate_statements_for_month,
    prepare_monthly_valuation,
    publish_statement,
    record_contribution_from_schedule,
    regenerate_statement,
    reopen_month,
    void_statement,
)


class Milestone6StatementTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_root)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.media_root, ignore_errors=True))

        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        self.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        self.treasurer = self._create_profile_user("treasurer.m6@firstprincipalfund.local", "Treasurer", "FPF-M6-T")
        self.auditor = self._create_profile_user("auditor.m6@firstprincipalfund.local", "Auditor", "FPF-M6-A")

    def _create_profile_user(self, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = self.User.objects.create_user(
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
            default_currency=self.fund.base_currency,
            date_joined_fund=date.today(),
        )
        return user

    def _closed_valuation(self):
        result = generate_monthly_contribution_schedules(self.fund, 2026, 6, self.admin)
        for schedule in result["created"] + result["existing"]:
            record_contribution_from_schedule(
                schedule,
                amount=Decimal("100.00"),
                transaction_date=date(2026, 6, 14),
                actor=self.admin,
            )
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        return close_month(valuation, self.admin, override=True, reason="Milestone 6 test close")

    def test_statement_cannot_be_generated_for_unclosed_valuation(self):
        valuation = prepare_monthly_valuation(self.fund, 2026, 6, self.admin)
        snapshot = valuation.member_snapshots.first()
        with self.assertRaises(ValidationError):
            generate_statement_for_member_snapshot(snapshot, self.admin)

    def test_statement_can_be_generated_for_closed_valuation_and_matches_snapshot(self):
        valuation = self._closed_valuation()
        snapshot = valuation.member_snapshots.get(member=self.member1)
        statement = generate_statement_for_member_snapshot(snapshot, self.admin)

        self.assertEqual(statement.status, MemberMonthlyStatement.Status.GENERATED)
        self.assertEqual(statement.member_snapshot, snapshot)
        self.assertEqual(statement.opening_units, snapshot.opening_units)
        self.assertEqual(statement.units_issued, snapshot.units_issued)
        self.assertEqual(statement.closing_units, snapshot.closing_units)
        self.assertEqual(statement.closing_value, snapshot.closing_value)
        self.assertEqual(statement.unit_price, snapshot.unit_price)
        self.assertEqual(statement.fund_opening_nav, valuation.opening_nav)
        self.assertEqual(statement.fund_closing_nav, valuation.closing_nav)
        self.assertEqual(statement.fund_total_contributions, valuation.total_contributions)
        self.assertTrue(statement.pdf_file.name.endswith(".pdf"))

    def test_batch_generation_creates_one_statement_per_snapshot_and_is_idempotent(self):
        valuation = self._closed_valuation()
        first_run = generate_statements_for_month(valuation, self.admin)
        second_run = generate_statements_for_month(valuation, self.admin)

        self.assertEqual(len(first_run), valuation.member_snapshots.count())
        self.assertEqual(len(second_run), valuation.member_snapshots.count())
        self.assertEqual(
            MemberMonthlyStatement.objects.filter(monthly_valuation=valuation).exclude(status=MemberMonthlyStatement.Status.VOIDED).count(),
            valuation.member_snapshots.count(),
        )

    def test_published_statement_cannot_be_silently_overwritten(self):
        valuation = self._closed_valuation()
        snapshot = valuation.member_snapshots.get(member=self.member1)
        statement = publish_statement(generate_statement_for_member_snapshot(snapshot, self.admin), self.admin)

        with self.assertRaises(ValidationError):
            generate_statement_for_member_snapshot(snapshot, self.admin)
        statement.refresh_from_db()
        self.assertEqual(statement.status, MemberMonthlyStatement.Status.PUBLISHED)

    def test_voiding_published_statement_requires_reason_and_founder_admin(self):
        valuation = self._closed_valuation()
        statement = publish_statement(generate_statements_for_month(valuation, self.admin)[0], self.admin)

        with self.assertRaises(ValidationError):
            void_statement(statement, self.admin, "")
        with self.assertRaises(PermissionDenied):
            void_statement(statement, self.treasurer, "Treasurer cannot void published statements")

        voided = void_statement(statement, self.admin, "Incorrect statement batch")
        self.assertEqual(voided.status, MemberMonthlyStatement.Status.VOIDED)
        self.assertEqual(voided.void_reason, "Incorrect statement batch")

    def test_member_can_view_own_published_statement_only(self):
        valuation = self._closed_valuation()
        statements = generate_statements_for_month(valuation, self.admin)
        own_statement = publish_statement(
            MemberMonthlyStatement.objects.get(monthly_valuation=valuation, member=self.member1),
            self.admin,
        )
        unpublished_statement = MemberMonthlyStatement.objects.get(monthly_valuation=valuation, member=self.member2)
        other_published = publish_statement(unpublished_statement, self.admin)

        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("my_statement_detail", args=[own_statement.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_statement_download", args=[own_statement.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("statement_detail", args=[other_published.pk])).status_code, 403)

        hidden_statement = next(item for item in statements if item.member_id not in {self.member1.id, self.member2.id})
        self.assertEqual(self.client.get(reverse("statement_detail", args=[hidden_statement.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("my_statement_detail", args=[hidden_statement.pk])).status_code, 404)

    def test_member_cannot_view_own_unpublished_statement(self):
        valuation = self._closed_valuation()
        statement = generate_statement_for_member_snapshot(valuation.member_snapshots.get(member=self.member1), self.admin)

        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("statement_detail", args=[statement.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("my_statement_detail", args=[statement.pk])).status_code, 404)

    def test_auditor_can_view_statements_read_only(self):
        valuation = self._closed_valuation()
        statement = generate_statements_for_month(valuation, self.admin)[0]

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("statement_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("statement_detail", args=[statement.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("statement_download", args=[statement.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("statement_publish", args=[statement.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("statement_void", args=[statement.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("statement_regenerate", args=[statement.pk])).status_code, 403)

    def test_pdf_download_is_denied_for_unauthorised_users(self):
        valuation = self._closed_valuation()
        statement = generate_statement_for_member_snapshot(valuation.member_snapshots.get(member=self.member2), self.admin)

        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("statement_download", args=[statement.pk])).status_code, 403)

        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("statement_download", args=[statement.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_audit_logs_created_for_statement_lifecycle(self):
        valuation = self._closed_valuation()
        statement = publish_statement(generate_statements_for_month(valuation, self.admin)[0], self.admin)

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.client.get(reverse("statement_download", args=[statement.pk]))
        voided = void_statement(statement, self.admin, "Audit void")
        regenerated = regenerate_statement(voided, self.admin, "Audit regenerate")

        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("statement generated", actions)
        self.assertIn("monthly batch statements generated", actions)
        self.assertIn("PDF generated", actions)
        self.assertIn("statement published", actions)
        self.assertIn("statement downloaded by admin/auditor", actions)
        self.assertIn("statement voided", actions)
        self.assertIn("statement regenerated", actions)
        self.assertEqual(regenerated.statement_version, voided.statement_version + 1)

    def test_reopening_month_voids_existing_statements(self):
        valuation = self._closed_valuation()
        statement = publish_statement(generate_statements_for_month(valuation, self.admin)[0], self.admin)

        reopen_month(valuation, self.admin, "Restatement required")
        statement.refresh_from_db()
        self.assertEqual(statement.status, MemberMonthlyStatement.Status.VOIDED)
        self.assertIn("Monthly valuation reopened", statement.void_reason)
