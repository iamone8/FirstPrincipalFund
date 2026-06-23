from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    BackupRecord,
    Fund,
    GovernanceDecision,
    LedgerTransaction,
    MemberAccount,
    UnitTransaction,
    WithdrawalExecution,
    WithdrawalExecutionDecision,
    WithdrawalPaymentEvidence,
    WithdrawalPolicySetting,
    WithdrawalRequest,
)
from fund.services import (
    approve_withdrawal_execution,
    approve_withdrawal_request,
    complete_withdrawal_execution,
    create_withdrawal_execution,
    create_withdrawal_request,
    execute_withdrawal_redemption,
    get_withdrawal_policy,
    mark_withdrawal_payout_pending,
    mark_withdrawal_under_review,
    reconcile_withdrawal_executions,
    reverse_withdrawal_execution,
    review_withdrawal_execution,
    submit_withdrawal_request,
    update_withdrawal_policy,
    upload_withdrawal_payment_evidence,
    verify_withdrawal_payment_evidence,
)


class Milestone13WithdrawalExecutionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_milestone7_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        cls.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        cls.treasurer = cls._create_profile_user("treasurer.m13@firstprincipalfund.local", "Treasurer", "FPF-M13-T")
        cls.auditor = cls._create_profile_user("auditor.m13@firstprincipalfund.local", "Auditor", "FPF-M13-A")
        BackupRecord.objects.create(
            backup_reference="BACKUP-M13-TEST",
            backup_type=BackupRecord.BackupType.DATABASE,
            status=BackupRecord.Status.COMPLETED,
            storage_location="test",
            filename="backup-m13-test.json",
            created_by=cls.admin,
        )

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

    def _approved_request(self, label="Milestone 13 test request", amount=Decimal("10.00"), member=None):
        member = member or self.member1
        withdrawal_request = create_withdrawal_request(
            member,
            self.fund,
            WithdrawalRequest.RequestType.PARTIAL_WITHDRAWAL,
            label,
            requested_amount=amount,
            actor=self.admin,
        )
        submit_withdrawal_request(withdrawal_request, member.user)
        mark_withdrawal_under_review(withdrawal_request, self.treasurer, liquidity_status=WithdrawalRequest.LiquidityStatus.SUFFICIENT)
        approve_withdrawal_request(withdrawal_request, self.admin, f"Approve {label}")
        return mark_withdrawal_payout_pending(withdrawal_request, self.admin, f"Payout pending {label}")

    def _execution(self, label="Milestone 13 execution", units=Decimal("1.000000")):
        withdrawal_request = self._approved_request(label=label)
        return create_withdrawal_execution(withdrawal_request, self.treasurer, units_to_redeem=units, notes=label)

    def _approved_execution(self, label="Milestone 13 approved execution"):
        execution = self._execution(label=label)
        execution = review_withdrawal_execution(execution, self.treasurer, notes="Treasurer reviewed.")
        return approve_withdrawal_execution(execution, self.admin, "Founder Admin approved execution.")

    def _executed_execution(self, label="Milestone 13 executed execution"):
        execution = self._approved_execution(label=label)
        return execute_withdrawal_redemption(execution, self.treasurer, "Manual off-system payout will be recorded separately.")

    def _governance_decision(self):
        return GovernanceDecision.objects.create(
            title="Milestone 13 reversal authority",
            decision_type=GovernanceDecision.DecisionType.MEMBER_EXIT,
            status=GovernanceDecision.Status.APPROVED,
            description="Approve a withdrawal execution reversal.",
            proposed_by=self.admin,
            decision_date=date.today(),
            approved_by=self.admin,
            voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
        )

    def test_execution_creation_uses_closed_snapshot_decimal_calculation(self):
        execution = self._execution("M13 calculation")

        self.assertEqual(execution.status, WithdrawalExecution.Status.DRAFT)
        self.assertEqual(execution.units_to_redeem, Decimal("1.000000"))
        self.assertIsInstance(execution.net_payout_amount, Decimal)
        self.assertGreater(execution.gross_redemption_amount, Decimal("0.00"))
        self.assertEqual(execution.withdrawal_request.member_snapshot_id, execution.member_snapshot_id)

    def test_one_active_execution_per_withdrawal_request(self):
        withdrawal_request = self._approved_request(label="M13 active execution uniqueness")
        create_withdrawal_execution(withdrawal_request, self.treasurer, units_to_redeem=Decimal("1.000000"))

        with self.assertRaises(ValidationError):
            create_withdrawal_execution(withdrawal_request, self.treasurer, units_to_redeem=Decimal("1.000000"))

    def test_review_approval_and_decisions_are_immutable(self):
        execution = self._approved_execution("M13 immutable decisions")
        decision = execution.decisions.get(decision_type=WithdrawalExecutionDecision.DecisionType.APPROVED_FOR_EXECUTION)

        self.assertEqual(execution.status, WithdrawalExecution.Status.APPROVED_FOR_EXECUTION)
        decision.reason = "Try to change immutable timeline."
        with self.assertRaises(ValidationError):
            decision.save()
        with self.assertRaises(ValidationError):
            decision.delete()

    def test_execution_posts_withdrawal_ledger_and_redeems_units(self):
        account_before = MemberAccount.objects.get(member=self.member1, fund=self.fund)
        execution = self._executed_execution("M13 ledger and units")
        account_after = MemberAccount.objects.get(member=self.member1, fund=self.fund)

        self.assertEqual(execution.status, WithdrawalExecution.Status.EXECUTED)
        self.assertEqual(execution.linked_ledger_transaction.transaction_type, LedgerTransaction.TransactionType.WITHDRAWAL)
        self.assertEqual(execution.linked_ledger_transaction.status, LedgerTransaction.Status.POSTED)
        self.assertEqual(
            UnitTransaction.objects.get(ledger_transaction=execution.linked_ledger_transaction).transaction_type,
            UnitTransaction.TransactionType.UNITS_REDEEMED,
        )
        self.assertEqual(account_after.total_units, account_before.total_units - execution.units_to_redeem)

    def test_completed_execution_requires_verified_payment_evidence(self):
        execution = self._executed_execution("M13 evidence required")

        with self.assertRaises(ValidationError):
            complete_withdrawal_execution(execution, self.treasurer, "Cannot complete without verified evidence.")

        evidence = upload_withdrawal_payment_evidence(
            execution,
            self.treasurer,
            evidence_type=WithdrawalPaymentEvidence.EvidenceType.INTERNAL_PAYMENT_NOTE,
            amount=execution.net_payout_amount,
            currency=execution.currency,
            payment_date=date.today(),
            bank_reference="M13-EVIDENCE",
        )
        verify_withdrawal_payment_evidence(evidence, self.treasurer, notes="Evidence checked.")
        completed = complete_withdrawal_execution(execution, self.treasurer, "Verified evidence supports completion.")
        completed.withdrawal_request.refresh_from_db()

        self.assertEqual(completed.status, WithdrawalExecution.Status.COMPLETED)
        self.assertEqual(completed.withdrawal_request.status, WithdrawalRequest.Status.PAID_PLACEHOLDER)

    def test_completed_execution_financial_fields_are_immutable(self):
        execution = self._executed_execution("M13 immutable execution")
        evidence = upload_withdrawal_payment_evidence(
            execution,
            self.treasurer,
            evidence_type=WithdrawalPaymentEvidence.EvidenceType.INTERNAL_PAYMENT_NOTE,
            amount=execution.net_payout_amount,
            currency=execution.currency,
            payment_date=date.today(),
        )
        verify_withdrawal_payment_evidence(evidence, self.treasurer)
        completed = complete_withdrawal_execution(execution, self.treasurer, "Complete before immutability check.")

        completed.units_to_redeem = Decimal("0.500000")
        with self.assertRaises(ValidationError):
            completed.save()

    def test_reversal_creates_correction_ledger_and_restores_units(self):
        execution = self._executed_execution("M13 reversal")
        account_after_execution = MemberAccount.objects.get(member=self.member1, fund=self.fund)
        decision = self._governance_decision()

        reversed_execution = reverse_withdrawal_execution(execution, self.admin, "Correct the demo execution.", linked_governance_decision=decision)
        account_after_reversal = MemberAccount.objects.get(member=self.member1, fund=self.fund)

        self.assertEqual(reversed_execution.status, WithdrawalExecution.Status.REVERSED)
        self.assertIsNotNone(reversed_execution.linked_reversal_transaction)
        self.assertEqual(reversed_execution.linked_ledger_transaction.status, LedgerTransaction.Status.REVERSED)
        self.assertEqual(account_after_reversal.total_units, account_after_execution.total_units + execution.units_to_redeem)

    def test_reversal_requires_founder_admin_and_governance_decision(self):
        execution = self._executed_execution("M13 reversal permissions")

        with self.assertRaises(PermissionDenied):
            reverse_withdrawal_execution(execution, self.treasurer, "Treasurer cannot reverse.")
        with self.assertRaises(ValidationError):
            reverse_withdrawal_execution(execution, self.admin, "Governance evidence missing.")

    def test_policy_updates_are_founder_admin_only(self):
        policy = get_withdrawal_policy(self.fund)
        self.assertIsInstance(policy, WithdrawalPolicySetting)

        with self.assertRaises(PermissionDenied):
            update_withdrawal_policy(policy, self.treasurer, allow_withdrawal_execution=False)

        update_withdrawal_policy(policy, self.admin, allow_withdrawal_execution=False)
        policy.refresh_from_db()
        self.assertFalse(policy.allow_withdrawal_execution)

    def test_member_can_only_view_own_execution_and_auditor_is_read_only(self):
        execution = self._execution("M13 permissions")
        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("my_withdrawal_execution_detail", args=[execution.pk])).status_code, 200)
        self.client.logout()

        self.client.login(email=self.member2.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("my_withdrawal_execution_detail", args=[execution.pk])).status_code, 404)
        self.client.logout()

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("withdrawal_execution_detail", args=[execution.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("withdrawal_execution_review", args=[execution.pk])).status_code, 403)

    def test_reports_and_reconciliation_command(self):
        execution = self._executed_execution("M13 reports")
        evidence = upload_withdrawal_payment_evidence(
            execution,
            self.treasurer,
            evidence_type=WithdrawalPaymentEvidence.EvidenceType.INTERNAL_PAYMENT_NOTE,
            amount=execution.net_payout_amount,
            currency=execution.currency,
            payment_date=date.today(),
        )
        verify_withdrawal_payment_evidence(evidence, self.treasurer)
        complete_withdrawal_execution(execution, self.treasurer, "Complete for reports.")

        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("withdrawal_execution_reports"), {"report": "register", "format": "csv"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("withdrawal-executions-register", response["Content-Disposition"])
        self.assertEqual(reconcile_withdrawal_executions(), [])

        output = StringIO()
        call_command("reconcile_withdrawal_executions", stdout=output)
        self.assertIn("reconciliation passed", output.getvalue().lower())
        self.assertTrue(AuditLog.objects.filter(action="withdrawal execution completed").exists())
