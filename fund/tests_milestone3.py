from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import AuditLog, ContributionSchedule, Fund, LedgerTransaction, UnitTransaction
from fund.services import (
    cancel_contribution_schedule,
    generate_monthly_contribution_schedules,
    generate_schedule_for_member,
    record_contribution_from_schedule,
    waive_contribution_schedule,
)


class Milestone3ContributionTests(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        self.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        self.treasurer = self._create_profile_user("treasurer.m3@firstprincipalfund.local", "Treasurer", "FPF-M3-T")
        self.auditor = self._create_profile_user("auditor.m3@firstprincipalfund.local", "Auditor", "FPF-M3-A")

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

    def _schedule(self, member=None, year=2026, month=6):
        member = member or self.member1
        schedule, _ = generate_schedule_for_member(member, self.fund, year, month, self.admin)
        return schedule

    def test_schedule_generation_creates_one_schedule_per_active_member(self):
        result = generate_monthly_contribution_schedules(self.fund, 2026, 6, self.admin)
        self.assertEqual(len(result["created"]), 5)
        self.assertEqual(ContributionSchedule.objects.filter(fund=self.fund, due_month=date(2026, 6, 1)).count(), 5)

    def test_schedule_generation_is_idempotent(self):
        first = generate_monthly_contribution_schedules(self.fund, 2026, 6, self.admin)
        second = generate_monthly_contribution_schedules(self.fund, 2026, 6, self.admin)
        self.assertEqual(len(first["created"]), 5)
        self.assertEqual(len(second["created"]), 0)
        self.assertEqual(len(second["existing"]), 5)

    def test_suspended_and_withdrawn_members_do_not_get_schedules(self):
        self.member1.status = MemberProfile.Status.SUSPENDED
        self.member1.save(update_fields=["status"])
        self.member2.status = MemberProfile.Status.WITHDRAWN
        self.member2.save(update_fields=["status"])
        result = generate_monthly_contribution_schedules(self.fund, 2026, 7, self.admin)
        self.assertEqual(len(result["created"]), 3)
        self.assertFalse(ContributionSchedule.objects.filter(member=self.member1, due_month=date(2026, 7, 1)).exists())
        self.assertFalse(ContributionSchedule.objects.filter(member=self.member2, due_month=date(2026, 7, 1)).exists())

    def test_default_expected_amount_is_fund_monthly_amount(self):
        schedule = self._schedule()
        self.assertEqual(schedule.expected_amount, self.fund.monthly_contribution_amount)
        self.assertEqual(schedule.amount_outstanding, self.fund.monthly_contribution_amount)

    def test_recording_full_payment_marks_schedule_paid(self):
        schedule = self._schedule()
        ledger_transaction, schedule = record_contribution_from_schedule(
            schedule,
            amount=Decimal("100.00"),
            transaction_date=date(2026, 6, 14),
            actor=self.admin,
        )
        self.assertEqual(schedule.status, ContributionSchedule.Status.PAID)
        self.assertEqual(schedule.amount_paid, Decimal("100.00"))
        self.assertEqual(schedule.amount_outstanding, Decimal("0.00"))
        self.assertEqual(ledger_transaction.status, LedgerTransaction.Status.POSTED)

    def test_partial_payment_marks_schedule_partial(self):
        schedule = self._schedule()
        _, schedule = record_contribution_from_schedule(
            schedule,
            amount=Decimal("40.00"),
            transaction_date=date(2026, 6, 14),
            actor=self.admin,
        )
        self.assertEqual(schedule.status, ContributionSchedule.Status.PARTIAL)
        self.assertEqual(schedule.amount_paid, Decimal("40.00"))
        self.assertEqual(schedule.amount_outstanding, Decimal("60.00"))

    def test_second_partial_payment_can_complete_schedule(self):
        schedule = self._schedule()
        _, schedule = record_contribution_from_schedule(schedule, amount=Decimal("40.00"), transaction_date=date(2026, 6, 14), actor=self.admin)
        _, schedule = record_contribution_from_schedule(schedule, amount=Decimal("60.00"), transaction_date=date(2026, 6, 15), actor=self.admin)
        self.assertEqual(schedule.status, ContributionSchedule.Status.PAID)
        self.assertEqual(schedule.amount_paid, Decimal("100.00"))
        self.assertEqual(schedule.amount_outstanding, Decimal("0.00"))

    def test_overpayment_marks_paid_and_shows_no_outstanding_balance(self):
        schedule = self._schedule()
        _, schedule = record_contribution_from_schedule(schedule, amount=Decimal("120.00"), transaction_date=date(2026, 6, 14), actor=self.admin)
        self.assertEqual(schedule.status, ContributionSchedule.Status.PAID)
        self.assertEqual(schedule.amount_outstanding, Decimal("0.00"))
        self.assertEqual(schedule.overpaid_amount, Decimal("20.00"))

    def test_missed_schedule_command_marks_overdue_pending_schedule_as_missed(self):
        schedule = self._schedule(year=2026, month=1)
        call_command("mark_missed_contributions", as_of="2026-02-01", verbosity=0)
        schedule.refresh_from_db()
        self.assertEqual(schedule.status, ContributionSchedule.Status.MISSED)

    def test_waived_schedule_requires_reason(self):
        schedule = self._schedule()
        with self.assertRaises(ValidationError):
            waive_contribution_schedule(schedule, self.admin, "")

    def test_cancelled_schedule_requires_reason(self):
        schedule = self._schedule()
        with self.assertRaises(ValidationError):
            cancel_contribution_schedule(schedule, self.admin, "")

    def test_linked_contribution_creates_ledger_and_unit_transaction(self):
        schedule = self._schedule()
        ledger_transaction, schedule = record_contribution_from_schedule(schedule, amount=Decimal("100.00"), transaction_date=date(2026, 6, 14), actor=self.admin)
        self.assertTrue(schedule.linked_ledger_transactions.filter(pk=ledger_transaction.pk).exists())
        self.assertTrue(UnitTransaction.objects.filter(ledger_transaction=ledger_transaction).exists())

    def test_member_cannot_see_another_members_contribution_schedule(self):
        schedule = self._schedule(member=self.member1)
        self.client.login(email=self.member2.user.email, password="Founders!2026")
        response = self.client.get(reverse("contribution_schedule_detail", args=[schedule.pk]))
        self.assertIn(response.status_code, {403, 404})

    def test_auditor_cannot_record_contribution(self):
        schedule = self._schedule()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        response = self.client.get(reverse("contribution_record_payment", args=[schedule.pk]))
        self.assertEqual(response.status_code, 403)

    def test_treasurer_can_generate_schedules_and_record_contribution(self):
        self.client.login(email=self.treasurer.email, password="Founders!2026")
        response = self.client.post(reverse("contribution_schedule_generate"), {"year": 2026, "month": 8})
        self.assertEqual(response.status_code, 200)
        schedule = ContributionSchedule.objects.get(member=self.member1, fund=self.fund, due_month=date(2026, 8, 1))
        response = self.client.post(
            reverse("contribution_record_payment", args=[schedule.pk]),
            {"amount": "100.00", "transaction_date": "2026-08-14", "description": "Treasurer payment"},
        )
        self.assertEqual(response.status_code, 302)
        schedule.refresh_from_db()
        self.assertEqual(schedule.status, ContributionSchedule.Status.PAID)

    def test_audit_logs_created_for_generation_payment_waive_cancel_and_missed(self):
        schedule = self._schedule(year=2026, month=9)
        record_contribution_from_schedule(schedule, amount=Decimal("20.00"), transaction_date=date(2026, 9, 14), actor=self.admin)
        waive_schedule = self._schedule(member=self.member2, year=2026, month=10)
        waive_contribution_schedule(waive_schedule, self.admin, "Approved exception")
        cancel_schedule = self._schedule(member=self.member2, year=2026, month=11)
        cancel_contribution_schedule(cancel_schedule, self.admin, "Created in error")
        missed_schedule = self._schedule(member=self.member2, year=2026, month=1)
        call_command("mark_missed_contributions", as_of="2026-02-01", verbosity=0)
        missed_schedule.refresh_from_db()
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("contribution schedule generated", actions)
        self.assertIn("contribution recorded from schedule", actions)
        self.assertIn("schedule waived", actions)
        self.assertIn("schedule cancelled", actions)
        self.assertIn("schedule marked missed", actions)
