from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    Currency,
    Fund,
    LedgerTransaction,
    LoanAccount,
    LoanApplication,
    LoanApplicationDecision,
    LoanDisbursementEvidence,
    LoanGuarantor,
    LoanPolicySetting,
    LoanProduct,
    LoanRepayment,
)
from fund.services import (
    accept_loan_guarantee,
    add_loan_guarantor,
    approve_loan_application,
    convert_application_to_loan_account,
    create_loan_application,
    create_loan_product,
    create_loan_repayment,
    get_active_loan_policy,
    post_loan_disbursement,
    post_loan_repayment,
    reject_loan_application,
    reverse_loan_repayment,
    submit_loan_application,
    upload_loan_disbursement_evidence,
    verify_loan_disbursement_evidence,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone18LoanModuleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_milestone17_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.currency = Currency.objects.get(code="GBP")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member_user = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.member2_user = cls.User.objects.get(email="founder.member2@firstprincipalfund.local")
        cls.member = cls.member_user.profile
        cls.member2 = cls.member2_user.profile
        cls.auditor = cls._create_profile_user("auditor.m18@firstprincipalfund.local", "Auditor", "FPF-M18-A")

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
        policy = get_active_loan_policy(self.fund)
        policy.allow_loans = True
        policy.require_guarantors = True
        policy.minimum_guarantors = 1
        policy.maximum_active_loans_per_member = 3
        policy.maximum_loan_amount_percent_of_member_value = Decimal("100.0000")
        policy.maximum_loan_amount_absolute = Decimal("5000.00")
        policy.minimum_membership_months = 0
        policy.require_no_overdue_contributions = False
        policy.require_current_governance_acknowledgements = False
        policy.require_backup_before_disbursement_posting = False
        policy.interest_enabled = False
        policy.default_interest_rate_percent = Decimal("0.0000")
        policy.interest_method = LoanPolicySetting.InterestMethod.NONE
        policy.updated_by = self.admin
        policy.save()
        self.product = create_loan_product(
            fund=self.fund,
            actor=self.admin,
            name="M18 Test Loan",
            status=LoanProduct.Status.ACTIVE,
            minimum_amount=Decimal("50.00"),
            maximum_amount=Decimal("1000.00"),
            currency=self.currency,
            minimum_term_months=1,
            maximum_term_months=6,
            interest_rate_percent=Decimal("0.0000"),
            interest_method=LoanPolicySetting.InterestMethod.NONE,
            requires_guarantors=True,
            minimum_guarantors=1,
        )

    def _approved_account(self):
        application = create_loan_application(
            member=self.member,
            actor=self.member_user,
            loan_product=self.product,
            requested_amount=Decimal("300.00"),
            currency=self.currency,
            requested_term_months=3,
            proposed_purpose="M18 workflow test",
            repayment_source="Internal test source",
        )
        submit_loan_application(application, self.member_user)
        guarantor = add_loan_guarantor(
            application,
            guarantor_member=self.member2,
            actor=self.admin,
            guaranteed_amount=Decimal("300.00"),
        )
        accept_loan_guarantee(guarantor, self.member2_user, "Accepted for test.")
        approve_loan_application(application, self.admin, reason="Approved for test.")
        return convert_application_to_loan_account(application, self.admin)

    def test_application_approval_is_audited_and_does_not_post_ledger(self):
        application = create_loan_application(
            member=self.member,
            actor=self.member_user,
            loan_product=self.product,
            requested_amount=Decimal("250.00"),
            currency=self.currency,
            requested_term_months=3,
            proposed_purpose="M18 application approval test",
        )
        submit_loan_application(application, self.member_user)
        guarantor = add_loan_guarantor(application, guarantor_member=self.member2, actor=self.admin)
        accept_loan_guarantee(guarantor, self.member2_user, "Accepted.")
        before_ledger = LedgerTransaction.objects.count()

        approve_loan_application(application, self.admin, reason="Governance-approved test.")
        application.refresh_from_db()

        self.assertEqual(application.status, LoanApplication.Status.APPROVED)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertTrue(
            LoanApplicationDecision.objects.filter(
                loan_application=application,
                decision_type=LoanApplicationDecision.DecisionType.APPROVED,
            ).exists()
        )

    def test_disbursement_repayment_and_reversal_use_immutable_ledger(self):
        account = self._approved_account()
        evidence = upload_loan_disbursement_evidence(
            account,
            self.admin,
            evidence_type=LoanDisbursementEvidence.EvidenceType.INTERNAL_DISBURSEMENT_NOTE,
            file=ContentFile(b"test evidence", name="loan-test.txt"),
            amount=account.principal_amount,
            currency=account.currency,
            disbursement_date=date.today(),
        )
        verify_loan_disbursement_evidence(evidence, self.admin, notes="Verified.")
        post_loan_disbursement(account, self.admin)
        account.refresh_from_db()

        self.assertEqual(account.status, LoanAccount.Status.ACTIVE)
        self.assertEqual(account.linked_disbursement_ledger_transaction.transaction_type, LedgerTransaction.TransactionType.LOAN_DISBURSEMENT)

        schedule = account.repayment_schedules.first()
        repayment = create_loan_repayment(
            account,
            actor=self.admin,
            amount=Decimal("100.00"),
            repayment_date=date.today(),
            repayment_schedule=schedule,
        )
        post_loan_repayment(repayment, self.admin)
        repayment.refresh_from_db()
        account.refresh_from_db()

        self.assertEqual(repayment.status, LoanRepayment.Status.POSTED)
        self.assertEqual(repayment.linked_ledger_transaction.transaction_type, LedgerTransaction.TransactionType.LOAN_REPAYMENT)
        self.assertEqual(account.total_repaid_amount, Decimal("100.00"))

        reverse_loan_repayment(repayment, self.admin, "Test correction.")
        repayment.refresh_from_db()
        account.refresh_from_db()

        self.assertEqual(repayment.status, LoanRepayment.Status.REVERSED)
        self.assertIsNotNone(repayment.linked_reversal_transaction)
        self.assertEqual(account.total_repaid_amount, Decimal("0.00"))

    def test_rejection_requires_founder_admin_and_decisions_are_immutable(self):
        application = create_loan_application(
            member=self.member,
            actor=self.member_user,
            loan_product=self.product,
            requested_amount=Decimal("200.00"),
            currency=self.currency,
            requested_term_months=2,
            proposed_purpose="M18 rejection test",
        )
        submit_loan_application(application, self.member_user)
        with self.assertRaises(Exception):
            reject_loan_application(application, self.member2_user, "No.")
        reject_loan_application(application, self.admin, "Policy reason.")
        decision = application.decisions.get(decision_type=LoanApplicationDecision.DecisionType.REJECTED)
        decision.reason = "Mutated"
        with self.assertRaises(Exception):
            decision.save()

    def test_routes_enforce_member_scope_and_auditor_read_only(self):
        account = self._approved_account()
        self.client.force_login(self.admin)
        for route in [
            reverse("loan_dashboard"),
            reverse("loan_product_list"),
            reverse("loan_application_list"),
            reverse("loan_application_detail", args=[account.loan_application.pk]),
            reverse("loan_account_list"),
            reverse("loan_account_detail", args=[account.pk]),
            reverse("loan_policy"),
            reverse("loan_reports"),
        ]:
            self.assertEqual(self.client.get(route).status_code, 200, route)

        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get(reverse("my_loans")).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_loan_account_detail", args=[account.pk])).status_code, 200)

        self.client.force_login(self.member2_user)
        self.assertEqual(self.client.get(reverse("my_loan_account_detail", args=[account.pk])).status_code, 404)

        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse("loan_dashboard")).status_code, 200)
        self.assertEqual(self.client.post(reverse("loan_application_approve", args=[account.loan_application.pk]), {}).status_code, 403)

    def test_commands_and_reports_are_available(self):
        account = self._approved_account()
        out = StringIO()
        call_command("generate_loan_repayment_schedules", stdout=out)
        self.assertIn("Generated schedules", out.getvalue())
        out = StringIO()
        call_command("reconcile_loan_accounts", stdout=out)
        self.assertIn("Loan reconciliation", out.getvalue())

        self.client.force_login(self.admin)
        response = self.client.get(reverse("loan_reports"), {"report": "accounts", "format": "csv"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(account.loan_reference, response.content.decode())
        self.assertTrue(AuditLog.objects.filter(action="loan report exported").exists())
