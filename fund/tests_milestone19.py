from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import (
    Currency,
    Fund,
    LedgerTransaction,
    LoanAccount,
    LoanArrearsRecord,
    LoanControlDecision,
    LoanGuarantorExposure,
    LoanPolicySetting,
    LoanProduct,
    LoanRepaymentSchedule,
    LoanRestructureRequest,
    LoanWriteOffRequest,
)
from fund.services import (
    accept_loan_guarantee,
    add_loan_guarantor,
    approve_loan_application,
    approve_loan_restructure_request,
    approve_loan_writeoff_request,
    calculate_guarantor_exposure,
    convert_application_to_loan_account,
    create_loan_application,
    create_loan_product,
    create_loan_restructure_request,
    create_loan_writeoff_request,
    detect_loan_arrears,
    generate_loan_repayment_schedule,
    implement_loan_restructure_request,
    post_loan_writeoff,
    reverse_loan_writeoff,
    submit_loan_application,
    submit_loan_restructure_request,
    submit_loan_writeoff_request,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone19LoanControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_milestone17_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.currency = Currency.objects.get(code="GBP")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member_user = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.other_user = cls.User.objects.get(email="founder.member2@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m19@firstprincipalfund.local", "Auditor", "FPF-M19-A")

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

    def setUp(self):
        self.policy = self.fund.loan_policy
        self.policy.arrears_detection_enabled = True
        self.policy.grace_period_days = 0
        self.policy.warning_after_days_overdue = 1
        self.policy.high_risk_after_days_overdue = 30
        self.policy.critical_after_days_overdue = 60
        self.policy.default_watch_after_days_overdue = 90
        self.policy.require_governance_for_restructure = False
        self.policy.require_governance_for_writeoff = False
        self.policy.require_backup_before_writeoff_posting = False
        self.policy.allow_partial_writeoff = True
        self.policy.include_arrears_in_member_statement = True
        self.policy.interest_enabled = True
        self.policy.default_interest_rate_percent = Decimal("5.0000")
        self.policy.interest_method = LoanPolicySetting.InterestMethod.FLAT
        self.policy.save()
        product = create_loan_product(
            fund=self.fund,
            actor=self.admin,
            name="M19 Test Loan",
            status=LoanProduct.Status.ACTIVE,
            minimum_amount=Decimal("50.00"),
            maximum_amount=Decimal("1000.00"),
            currency=self.currency,
            minimum_term_months=1,
            maximum_term_months=6,
            interest_rate_percent=Decimal("5.0000"),
            interest_method=LoanPolicySetting.InterestMethod.FLAT,
            requires_guarantors=True,
            minimum_guarantors=1,
        )
        application = create_loan_application(
            member=self.member_user.profile,
            actor=self.member_user,
            loan_product=product,
            requested_amount=Decimal("300.00"),
            currency=self.currency,
            requested_term_months=3,
            proposed_purpose="M19 workflow test",
            repayment_source="Internal test source",
        )
        submit_loan_application(application, self.member_user)
        guarantor = add_loan_guarantor(
            application,
            guarantor_member=self.other_user.profile,
            actor=self.admin,
            guaranteed_amount=Decimal("300.00"),
        )
        accept_loan_guarantee(guarantor, self.other_user, "Accepted for M19 test.")
        approve_loan_application(application, self.admin, reason="Approved for M19 test.")
        self.account = convert_application_to_loan_account(application, self.admin)
        self.account.status = LoanAccount.Status.ACTIVE
        self.account.save(update_fields=["status"])
        generate_loan_repayment_schedule(self.account, actor=self.admin)
        self.account.refresh_from_db()

    def _make_overdue_schedule(self, days=45):
        schedule = (
            self.account.repayment_schedules.exclude(
                status__in=[
                    LoanRepaymentSchedule.Status.PAID,
                    LoanRepaymentSchedule.Status.CANCELLED,
                    LoanRepaymentSchedule.Status.WAIVED,
                ]
            )
            .order_by("installment_number")
            .first()
        )
        self.assertIsNotNone(schedule)
        schedule.due_date = date.today() - timedelta(days=days)
        schedule.status = LoanRepaymentSchedule.Status.OVERDUE
        schedule.save(update_fields=["due_date", "status", "updated_at"])
        return schedule

    def test_arrears_detection_is_idempotent_and_does_not_mutate_ledger(self):
        self._make_overdue_schedule()
        before_ledger = LedgerTransaction.objects.count()
        result = detect_loan_arrears(fund=self.fund, as_of_date=date.today(), actor=self.admin)
        result_again = detect_loan_arrears(fund=self.fund, as_of_date=date.today(), actor=self.admin)

        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertGreaterEqual(len(result["records"]), 1)
        self.assertEqual(LoanArrearsRecord.objects.filter(loan_account=self.account).count(), 1)
        record = LoanArrearsRecord.objects.get(loan_account=self.account)
        self.assertEqual(record.severity, LoanArrearsRecord.Severity.HIGH)
        self.assertEqual(len(result_again["records"]), 1)
        self.assertTrue(
            LoanControlDecision.objects.filter(
                loan_account=self.account,
                decision_type__in=[
                    LoanControlDecision.DecisionType.ARREARS_DETECTED,
                    LoanControlDecision.DecisionType.ARREARS_UPDATED,
                ],
            ).exists()
        )

    def test_guarantor_exposure_recalculation_uses_current_balance(self):
        self._make_overdue_schedule()
        detect_loan_arrears(fund=self.fund, as_of_date=date.today(), actor=self.admin)

        exposures = calculate_guarantor_exposure(self.account, actor=self.admin)

        self.assertGreaterEqual(len(exposures), 1)
        exposure = LoanGuarantorExposure.objects.get(loan_account=self.account)
        self.assertEqual(exposure.borrower_outstanding_balance, self.account.outstanding_total)
        self.assertGreater(exposure.current_exposure_amount, Decimal("0.00"))
        self.assertGreater(exposure.borrower_total_overdue, Decimal("0.00"))

    def test_restructure_approval_does_not_post_ledger_and_implementation_replaces_future_unpaid_rows(self):
        before_ledger = LedgerTransaction.objects.count()
        before_schedule_count = self.account.repayment_schedules.count()
        restructure = create_loan_restructure_request(
            self.account,
            self.member_user,
            {
                "request_type": LoanRestructureRequest.RequestType.PAYMENT_PLAN,
                "reason": "Need short payment plan.",
                "borrower_notes": "Test borrower note.",
                "proposed_term_months": 2,
                "proposed_next_due_date": date.today() + timedelta(days=15),
                "proposed_installment_amount": Decimal("100.00"),
                "proposed_notes": "Test proposal.",
            },
        )
        submit_loan_restructure_request(restructure, self.member_user)
        approve_loan_restructure_request(restructure, self.admin, reason="Approved test.")
        restructure.refresh_from_db()

        self.assertEqual(restructure.status, LoanRestructureRequest.Status.APPROVED)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)

        implement_loan_restructure_request(restructure, self.admin, reason="Implement test.")
        restructure.refresh_from_db()

        self.assertEqual(restructure.status, LoanRestructureRequest.Status.IMPLEMENTED)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertGreaterEqual(self.account.repayment_schedules.count(), before_schedule_count)
        self.assertTrue(
            LoanControlDecision.objects.filter(
                restructure_request=restructure,
                decision_type=LoanControlDecision.DecisionType.RESTRUCTURE_IMPLEMENTED,
            ).exists()
        )

    def test_writeoff_approval_posting_and_reversal_are_separate_audited_steps(self):
        before_ledger = LedgerTransaction.objects.count()
        writeoff = create_loan_writeoff_request(
            self.account,
            self.admin,
            {
                "writeoff_type": LoanWriteOffRequest.WriteOffType.PARTIAL_PRINCIPAL,
                "requested_principal_writeoff": Decimal("5.00"),
                "requested_interest_writeoff": Decimal("0.00"),
                "reason": "Test write-off control.",
                "evidence_summary": "Test evidence summary.",
            },
        )
        submit_loan_writeoff_request(writeoff, self.admin)
        approve_loan_writeoff_request(writeoff, self.admin, reason="Approved test.")
        writeoff.refresh_from_db()

        self.assertEqual(writeoff.status, LoanWriteOffRequest.Status.APPROVED)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)

        post_loan_writeoff(writeoff, self.admin, reason="Post test.")
        writeoff.refresh_from_db()
        self.assertEqual(writeoff.status, LoanWriteOffRequest.Status.POSTED)
        self.assertEqual(writeoff.linked_writeoff_ledger_transaction.transaction_type, LedgerTransaction.TransactionType.LOAN_WRITE_OFF)

        reverse_loan_writeoff(writeoff, self.admin, "Reverse test.")
        writeoff.refresh_from_db()
        self.assertEqual(writeoff.status, LoanWriteOffRequest.Status.REVERSED)
        self.assertIsNotNone(writeoff.linked_reversal_ledger_transaction)

    def test_routes_and_commands_are_available(self):
        self._make_overdue_schedule()
        detect_loan_arrears(fund=self.fund, as_of_date=date.today(), actor=self.admin)
        calculate_guarantor_exposure(self.account, actor=self.admin)

        self.client.force_login(self.admin)
        for route in [
            reverse("loan_risk_dashboard"),
            reverse("loan_arrears_list"),
            reverse("loan_arrears_detail", args=[LoanArrearsRecord.objects.get(loan_account=self.account).pk]),
            reverse("loan_guarantor_exposure_list"),
            reverse("loan_reminder_list"),
            reverse("loan_restructure_list"),
            reverse("loan_writeoff_list"),
            reverse("loan_risk_policy"),
            reverse("loan_risk_reports"),
        ]:
            self.assertEqual(self.client.get(route).status_code, 200, route)

        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get(reverse("my_loan_arrears")).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_loan_restructures")).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_loan_writeoffs")).status_code, 200)

        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse("loan_risk_dashboard")).status_code, 200)
        self.assertEqual(self.client.post(reverse("loan_risk_dashboard"), {"action": "detect-arrears"}).status_code, 403)

        for command_name in [
            "detect_loan_arrears",
            "recalculate_guarantor_exposures",
            "generate_loan_reminders",
            "reconcile_loan_controls",
        ]:
            out = StringIO()
            call_command(command_name, stdout=out)
            self.assertTrue(out.getvalue().strip(), command_name)

        response = self.client.get(reverse("loan_risk_reports"), {"report": "arrears", "format": "csv"})
        self.assertEqual(response.status_code, 200)
