from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    Fund,
    LedgerTransaction,
    MemberMonthlySnapshot,
    UnitTransaction,
    WithdrawalDecision,
    WithdrawalPolicySetting,
    WithdrawalRequest,
)
from fund.services import (
    approve_withdrawal_request,
    cancel_withdrawal_request,
    close_month,
    create_withdrawal_request,
    expire_old_withdrawal_requests,
    generate_monthly_contribution_schedules,
    get_withdrawal_policy,
    mark_withdrawal_payout_pending,
    mark_withdrawal_under_review,
    prepare_monthly_valuation,
    record_contribution_from_schedule,
    refresh_withdrawal_estimate,
    reject_withdrawal_request,
    request_withdrawal_info,
    submit_withdrawal_request,
    update_withdrawal_policy,
)


class Milestone7WithdrawalTests(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        self.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        self.treasurer = self._create_profile_user("treasurer.m7@firstprincipalfund.local", "Treasurer", "FPF-M7-T")
        self.secretary = self._create_profile_user("secretary.m7@firstprincipalfund.local", "Secretary", "FPF-M7-S")
        self.auditor = self._create_profile_user("auditor.m7@firstprincipalfund.local", "Auditor", "FPF-M7-A")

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
        return close_month(valuation, self.admin, override=True, reason="Milestone 7 test close")

    def _draft_request(self, member=None, request_type=WithdrawalRequest.RequestType.FULL_EXIT, **kwargs):
        return create_withdrawal_request(
            member or self.member1,
            self.fund,
            request_type,
            kwargs.pop("reason", "Milestone 7 test withdrawal request."),
            actor=kwargs.pop("actor", (member or self.member1).user),
            **kwargs,
        )

    def test_policy_defaults_are_created_for_fund(self):
        policy = get_withdrawal_policy(self.fund)
        self.assertIsInstance(policy, WithdrawalPolicySetting)
        self.assertEqual(policy.default_notice_period_days, 30)
        self.assertEqual(policy.maximum_payout_delay_days, 90)
        self.assertTrue(policy.allow_partial_withdrawals)

    def test_member_can_create_own_withdrawal_request(self):
        valuation = self._closed_valuation()
        snapshot = MemberMonthlySnapshot.objects.get(monthly_valuation=valuation, member=self.member1)

        withdrawal_request = self._draft_request()

        self.assertEqual(withdrawal_request.status, WithdrawalRequest.Status.DRAFT)
        self.assertEqual(withdrawal_request.latest_closed_valuation, valuation)
        self.assertEqual(withdrawal_request.member_snapshot, snapshot)
        self.assertEqual(withdrawal_request.estimated_payout, snapshot.closing_value)
        self.assertIsInstance(withdrawal_request.estimated_payout, Decimal)

    def test_member_cannot_create_request_for_another_member(self):
        self._closed_valuation()
        with self.assertRaises(PermissionDenied):
            create_withdrawal_request(
                self.member2,
                self.fund,
                WithdrawalRequest.RequestType.FULL_EXIT,
                "Attempt on another member account.",
                actor=self.member1.user,
            )

    def test_estimate_uses_latest_closed_snapshot_not_live_ledger(self):
        valuation = self._closed_valuation()
        snapshot = MemberMonthlySnapshot.objects.get(monthly_valuation=valuation, member=self.member1)
        july_schedules = generate_monthly_contribution_schedules(self.fund, 2026, 7, self.admin)
        july_schedule = next(schedule for schedule in july_schedules["created"] + july_schedules["existing"] if schedule.member_id == self.member1.id)
        record_contribution_from_schedule(
            july_schedule,
            amount=Decimal("50.00"),
            transaction_date=date(2026, 7, 5),
            actor=self.admin,
        )

        withdrawal_request = self._draft_request()

        self.assertEqual(withdrawal_request.latest_closed_valuation, valuation)
        self.assertEqual(withdrawal_request.estimated_payout, snapshot.closing_value)

    def test_estimate_is_manual_review_when_no_member_snapshot_exists(self):
        self._closed_valuation()
        new_member_user = self._create_profile_user("late.member.m7@firstprincipalfund.local", "Founder Member", "FPF-M7-LATE")
        late_member = new_member_user.profile

        withdrawal_request = create_withdrawal_request(
            late_member,
            self.fund,
            WithdrawalRequest.RequestType.FULL_EXIT,
            "Late member has no closed snapshot yet.",
            actor=late_member.user,
        )

        self.assertIsNone(withdrawal_request.member_snapshot)
        self.assertIsNone(withdrawal_request.estimated_payout)
        self.assertEqual(withdrawal_request.liquidity_status, WithdrawalRequest.LiquidityStatus.MANUAL_REVIEW_REQUIRED)

    def test_partial_amount_is_capped_and_partial_percentage_uses_decimal_snapshot_value(self):
        valuation = self._closed_valuation()
        snapshot = MemberMonthlySnapshot.objects.get(monthly_valuation=valuation, member=self.member1)

        capped = self._draft_request(
            request_type=WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL,
            requested_amount=snapshot.closing_value + Decimal("1000.00"),
        )
        percentage = self._draft_request(
            request_type=WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL,
            requested_percentage=Decimal("25.0000"),
        )

        self.assertEqual(capped.estimated_payout, snapshot.closing_value)
        self.assertEqual(percentage.estimated_payout, Decimal(snapshot.closing_value * Decimal("0.25")).quantize(Decimal("0.01")))

    def test_submission_and_review_actions_create_immutable_decisions(self):
        self._closed_valuation()
        withdrawal_request = self._draft_request()
        submitted = submit_withdrawal_request(withdrawal_request, self.member1.user)
        reviewed = mark_withdrawal_under_review(submitted, self.treasurer, liquidity_status=WithdrawalRequest.LiquidityStatus.SUFFICIENT)
        decision = reviewed.decisions.get(decision_type=WithdrawalDecision.DecisionType.REVIEWED)

        self.assertEqual(reviewed.status, WithdrawalRequest.Status.UNDER_REVIEW)
        decision.reason = "Try to mutate immutable decision"
        with self.assertRaises(ValidationError):
            decision.save()
        with self.assertRaises(ValidationError):
            decision.delete()

    def test_invalid_status_transitions_are_rejected(self):
        self._closed_valuation()
        withdrawal_request = self._draft_request()

        with self.assertRaises(ValidationError):
            approve_withdrawal_request(withdrawal_request, self.admin, "Cannot approve draft")
        submitted = submit_withdrawal_request(withdrawal_request, self.member1.user)
        with self.assertRaises(ValidationError):
            submit_withdrawal_request(submitted, self.member1.user)

    def test_approval_and_payout_pending_do_not_post_withdrawal_ledger_or_redeem_units(self):
        self._closed_valuation()
        withdrawal_request = submit_withdrawal_request(self._draft_request(), self.member1.user)
        withdrawal_request = mark_withdrawal_under_review(withdrawal_request, self.treasurer)
        withdrawal_ledger_count = LedgerTransaction.objects.filter(transaction_type=LedgerTransaction.TransactionType.WITHDRAWAL).count()
        redeemed_unit_count = UnitTransaction.objects.filter(transaction_type=UnitTransaction.TransactionType.UNITS_REDEEMED).count()

        approved = approve_withdrawal_request(withdrawal_request, self.admin, "Approved for workflow only.")
        payout_pending = mark_withdrawal_payout_pending(approved, self.admin, "Payout placeholder only.")

        self.assertEqual(payout_pending.status, WithdrawalRequest.Status.PAYOUT_PENDING)
        self.assertEqual(LedgerTransaction.objects.filter(transaction_type=LedgerTransaction.TransactionType.WITHDRAWAL).count(), withdrawal_ledger_count)
        self.assertEqual(UnitTransaction.objects.filter(transaction_type=UnitTransaction.TransactionType.UNITS_REDEEMED).count(), redeemed_unit_count)

    def test_final_approval_is_founder_admin_only(self):
        self._closed_valuation()
        withdrawal_request = mark_withdrawal_under_review(submit_withdrawal_request(self._draft_request(), self.member1.user), self.treasurer)

        with self.assertRaises(PermissionDenied):
            approve_withdrawal_request(withdrawal_request, self.treasurer, "Treasurer cannot approve")
        approved = approve_withdrawal_request(withdrawal_request, self.admin, "Founder Admin approval")
        self.assertEqual(approved.status, WithdrawalRequest.Status.APPROVED)

    def test_secretary_can_request_info_but_auditor_is_read_only(self):
        self._closed_valuation()
        under_review = mark_withdrawal_under_review(submit_withdrawal_request(self._draft_request(), self.member1.user), self.treasurer)

        info_requested = request_withdrawal_info(under_review, self.secretary, "Please attach supporting note.")
        self.assertEqual(info_requested.status, WithdrawalRequest.Status.INFO_REQUESTED)
        resubmitted = submit_withdrawal_request(info_requested, self.member1.user)
        under_review = mark_withdrawal_under_review(resubmitted, self.treasurer)
        with self.assertRaises(PermissionDenied):
            request_withdrawal_info(under_review, self.auditor, "Auditor cannot request info")

    def test_cancellation_requires_reason_and_records_member_or_admin_status(self):
        self._closed_valuation()
        draft = self._draft_request()
        with self.assertRaises(ValidationError):
            cancel_withdrawal_request(draft, self.member1.user, "")
        cancelled = cancel_withdrawal_request(draft, self.member1.user, "No longer needed.")
        self.assertEqual(cancelled.status, WithdrawalRequest.Status.CANCELLED_BY_MEMBER)

        active = mark_withdrawal_under_review(submit_withdrawal_request(self._draft_request(member=self.member2), self.member2.user), self.treasurer)
        admin_cancelled = cancel_withdrawal_request(active, self.admin, "Admin governance cancellation.")
        self.assertEqual(admin_cancelled.status, WithdrawalRequest.Status.CANCELLED_BY_ADMIN)

    def test_policy_updates_are_founder_admin_only(self):
        policy = get_withdrawal_policy(self.fund)
        with self.assertRaises(PermissionDenied):
            update_withdrawal_policy(policy, self.treasurer, minimum_partial_withdrawal_amount=Decimal("10.00"))

        updated = update_withdrawal_policy(policy, self.admin, minimum_partial_withdrawal_amount=Decimal("10.00"))
        self.assertEqual(updated.minimum_partial_withdrawal_amount, Decimal("10.00"))

    def test_refresh_estimate_requires_financial_review_permission_and_audits(self):
        self._closed_valuation()
        withdrawal_request = self._draft_request()

        with self.assertRaises(PermissionDenied):
            refresh_withdrawal_estimate(withdrawal_request, self.member1.user, reason="Member cannot refresh")
        refreshed = refresh_withdrawal_estimate(withdrawal_request, self.treasurer, reason="Treasurer refreshed estimate.")

        self.assertEqual(refreshed.status, WithdrawalRequest.Status.DRAFT)
        self.assertTrue(refreshed.decisions.filter(decision_type=WithdrawalDecision.DecisionType.ESTIMATE_REFRESHED).exists())
        self.assertTrue(AuditLog.objects.filter(action="withdrawal estimate refreshed").exists())

    def test_expire_old_active_requests(self):
        self._closed_valuation()
        submitted = submit_withdrawal_request(self._draft_request(), self.member1.user)
        submitted.expiry_date = date(2026, 1, 1)
        submitted.save(update_fields=["expiry_date", "updated_at"])

        expired = expire_old_withdrawal_requests(date(2026, 1, 2), actor=self.admin)

        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0].status, WithdrawalRequest.Status.EXPIRED)
        self.assertTrue(expired[0].decisions.filter(decision_type=WithdrawalDecision.DecisionType.EXPIRED).exists())

    def test_audit_logs_created_for_withdrawal_lifecycle(self):
        self._closed_valuation()
        withdrawal_request = self._draft_request()
        withdrawal_request = submit_withdrawal_request(withdrawal_request, self.member1.user)
        withdrawal_request = mark_withdrawal_under_review(withdrawal_request, self.treasurer)
        reject_withdrawal_request(withdrawal_request, self.admin, "Audit rejection.")

        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("withdrawal request created", actions)
        self.assertIn("withdrawal estimate calculated", actions)
        self.assertIn("withdrawal request submitted", actions)
        self.assertIn("withdrawal status changed", actions)
        self.assertIn("withdrawal request rejected", actions)

    def test_member_views_only_show_own_withdrawals(self):
        self._closed_valuation()
        own_request = self._draft_request(member=self.member1)
        other_request = self._draft_request(member=self.member2)

        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("my_withdrawals")).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_withdrawal_detail", args=[own_request.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_withdrawal_detail", args=[other_request.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("withdrawal_detail", args=[other_request.pk])).status_code, 403)

    def test_staff_views_and_read_only_auditor_permissions(self):
        self._closed_valuation()
        withdrawal_request = submit_withdrawal_request(self._draft_request(), self.member1.user)

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("withdrawal_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("withdrawal_detail", args=[withdrawal_request.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("withdrawal_review", args=[withdrawal_request.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("withdrawal_approve", args=[withdrawal_request.pk])).status_code, 403)

        self.client.login(email=self.treasurer.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("withdrawal_review", args=[withdrawal_request.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("withdrawal_approve", args=[withdrawal_request.pk])).status_code, 403)

    def test_seed_milestone7_demo_command_creates_requests_once(self):
        call_command("seed_milestone7_demo", verbosity=0)
        first_count = WithdrawalRequest.objects.count()
        call_command("seed_milestone7_demo", verbosity=0)

        self.assertGreaterEqual(first_count, 4)
        self.assertEqual(WithdrawalRequest.objects.count(), first_count)
