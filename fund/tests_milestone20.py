from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    Currency,
    DistributionDecision,
    DistributionDeclaration,
    DistributionEntitlement,
    DistributionPaymentEvidence,
    DistributionPolicySetting,
    Fund,
    GovernanceDecision,
    LedgerTransaction,
    MemberAccount,
    MemberMonthlySnapshot,
    MonthlyValuation,
    UnitTransaction,
)
from fund.services import (
    adjust_distribution_entitlement,
    approve_distribution_declaration,
    calculate_distribution_entitlements,
    complete_distribution_declaration,
    create_distribution_declaration,
    get_distribution_policy,
    mark_distribution_entitlement_paid,
    post_distribution_declaration,
    protected_distribution_evidence_download,
    refresh_month_close_checklist,
    reverse_distribution_declaration,
    review_distribution_declaration,
    submit_distribution_declaration,
    update_distribution_policy,
    upload_distribution_payment_evidence,
    verify_distribution_payment_evidence,
)
from fund.services import generate_statement_for_member_snapshot


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone20DistributionTests(TestCase):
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
        cls.auditor = cls._create_profile_user("auditor.m20@firstprincipalfund.local", "Auditor", "FPF-M20-A")
        cls.valuation = MonthlyValuation.objects.create(
            fund=cls.fund,
            year=2099,
            month=1,
            period_start=date(2099, 1, 1),
            period_end=date(2099, 1, 31),
            opening_nav=Decimal("1000.00"),
            total_contributions=Decimal("0.00"),
            total_expenses=Decimal("0.00"),
            total_income=Decimal("0.00"),
            total_adjustments=Decimal("0.00"),
            closing_nav=Decimal("600.00"),
            opening_units=Decimal("600.000000"),
            closing_units=Decimal("600.000000"),
            opening_unit_price=Decimal("1.000000"),
            closing_unit_price=Decimal("1.000000"),
            close_status=MonthlyValuation.CloseStatus.CLOSED,
            prepared_by=cls.admin,
            approved_by=cls.admin,
            closed_at=timezone.now(),
        )
        cls._ensure_account_and_snapshot(cls.admin.profile, Decimal("300.000000"), Decimal("300.00"))
        cls._ensure_account_and_snapshot(cls.member_user.profile, Decimal("100.000000"), Decimal("100.00"))
        cls._ensure_account_and_snapshot(cls.member2_user.profile, Decimal("200.000000"), Decimal("200.00"))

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

    @classmethod
    def _ensure_account_and_snapshot(cls, profile, units, value):
        MemberAccount.objects.update_or_create(
            member=profile,
            fund=cls.fund,
            defaults={
                "status": MemberAccount.Status.ACTIVE,
                "total_units": units,
                "current_value_base": value,
                "total_contributions_base": value,
            },
        )
        MemberMonthlySnapshot.objects.create(
            member=profile,
            fund=cls.fund,
            monthly_valuation=cls.valuation,
            year=cls.valuation.year,
            month=cls.valuation.month,
            opening_units=units,
            closing_units=units,
            opening_value=value,
            closing_value=value,
            unit_price=Decimal("1.000000"),
        )

    def setUp(self):
        self.policy = get_distribution_policy(self.fund)
        self.policy.allow_distributions = True
        self.policy.distribution_label = DistributionPolicySetting.DistributionLabel.MEMBER_DISTRIBUTION
        self.policy.require_governance_decision = False
        self.policy.require_backup_before_posting = False
        self.policy.require_published_statements_before_distribution = False
        self.policy.require_payment_evidence_before_completion = True
        self.policy.allow_distribution_when_loan_arrears_critical = True
        self.policy.allow_distribution_when_investment_risk_critical = True
        self.policy.allow_distribution_if_member_has_overdue_contributions = True
        self.policy.allow_distribution_if_member_has_active_loan_arrears = True
        self.policy.entitlement_basis = DistributionPolicySetting.EntitlementBasis.EQUAL_PER_MEMBER
        self.policy.default_tax_note = "Member distribution record only. Not tax or legal advice."
        self.policy.member_visible = True
        self.policy.updated_by = self.admin
        self.policy.save()

    def _governance_decision(self):
        return GovernanceDecision.objects.create(
            title="Milestone 20 distribution approval",
            decision_type=GovernanceDecision.DecisionType.FINANCIAL_DECISION,
            status=GovernanceDecision.Status.APPROVED,
            description="Approved distribution workflow test.",
            rationale="Test governance evidence.",
            proposed_by=self.admin,
            approved_by=self.admin,
            decision_date=date.today(),
            voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
        )

    def _declaration(self, reference="FPF-DIST-M20-TEST", amount=Decimal("90.00"), basis=None, governance_decision=None):
        return create_distribution_declaration(
            self.fund,
            self.admin,
            {
                "declaration_reference": reference,
                "title": reference,
                "source_basis": DistributionDeclaration.SourceBasis.GENERAL_SURPLUS,
                "monthly_valuation": self.valuation,
                "eligibility_date": self.valuation.period_end,
                "declaration_date": date.today(),
                "total_distribution_amount": amount,
                "currency": self.currency,
                "entitlement_basis": basis or DistributionPolicySetting.EntitlementBasis.EQUAL_PER_MEMBER,
                "linked_governance_decision": governance_decision,
                "tax_note": self.policy.default_tax_note,
            },
        )

    def _calculated_declaration(self, reference="FPF-DIST-M20-CALC-TEST", amount=Decimal("90.00"), basis=None):
        declaration = self._declaration(reference=reference, amount=amount, basis=basis)
        submit_distribution_declaration(declaration, self.admin)
        review_distribution_declaration(declaration, self.admin, notes="Reviewed for test.")
        approve_distribution_declaration(declaration, self.admin, reason="Approved for test.")
        calculate_distribution_entitlements(declaration, actor=self.admin)
        declaration.refresh_from_db()
        return declaration

    def _posted_declaration(self, reference="FPF-DIST-M20-POST-TEST", amount=Decimal("90.00"), basis=None):
        declaration = self._calculated_declaration(reference=reference, amount=amount, basis=basis)
        post_distribution_declaration(declaration, self.admin, reason="Post distribution test.")
        declaration.refresh_from_db()
        return declaration

    def test_policy_permissions_and_disabled_submission(self):
        response = self.client.get(reverse("distribution_policy"))
        self.assertEqual(response.status_code, 302)

        self.client.force_login(self.admin)
        response = self.client.get(reverse("distribution_policy"))
        self.assertEqual(response.status_code, 200)

        with self.assertRaises(PermissionDenied):
            update_distribution_policy(self.policy, self.member_user, allow_distributions=True)

        self.policy.allow_distributions = False
        self.policy.save(update_fields=["allow_distributions", "updated_at"])
        declaration = self._declaration(reference="FPF-DIST-M20-DISABLED")
        with self.assertRaises(ValidationError):
            submit_distribution_declaration(declaration, self.admin)

    def test_governance_requirement_blocks_approval_without_decision(self):
        self.policy.require_governance_decision = True
        self.policy.save(update_fields=["require_governance_decision", "updated_at"])
        declaration = self._declaration(reference="FPF-DIST-M20-GOV")
        submit_distribution_declaration(declaration, self.admin)
        review_distribution_declaration(declaration, self.admin, notes="Reviewed.")

        with self.assertRaises(ValidationError):
            approve_distribution_declaration(declaration, self.admin, reason="Missing governance.")

        decision = self._governance_decision()
        approve_distribution_declaration(declaration, self.admin, reason="Governance linked.", governance_decision=decision)
        declaration.refresh_from_db()
        self.assertEqual(declaration.status, DistributionDeclaration.Status.APPROVED)
        self.assertEqual(declaration.linked_governance_decision, decision)

    def test_approval_and_calculation_do_not_post_ledger_then_posting_uses_immutable_ledger(self):
        before_ledger = LedgerTransaction.objects.count()
        before_units = UnitTransaction.objects.count()
        declaration = self._declaration(reference="FPF-DIST-M20-LEDGER")
        submit_distribution_declaration(declaration, self.admin)
        approve_distribution_declaration(declaration, self.admin, reason="Approval only.")
        calculate_distribution_entitlements(declaration, actor=self.admin)

        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertEqual(UnitTransaction.objects.count(), before_units)

        post_distribution_declaration(declaration, self.admin, reason="Explicit posting.")
        declaration.refresh_from_db()
        self.assertEqual(declaration.status, DistributionDeclaration.Status.POSTED)
        self.assertEqual(declaration.linked_ledger_transaction.transaction_type, LedgerTransaction.TransactionType.MEMBER_DISTRIBUTION)
        self.assertEqual(declaration.linked_ledger_transaction.direction, LedgerTransaction.Direction.OUTFLOW)
        self.assertEqual(declaration.linked_ledger_transaction.status, LedgerTransaction.Status.POSTED)
        self.assertEqual(UnitTransaction.objects.count(), before_units)

    def test_equal_and_units_held_calculations_use_decimal_weights(self):
        equal_declaration = self._calculated_declaration(reference="FPF-DIST-M20-EQUAL", amount=Decimal("90.00"))
        equal_amounts = {row.net_amount for row in equal_declaration.entitlements.all()}
        self.assertEqual(len(equal_amounts), 1)
        self.assertEqual(sum((row.net_amount for row in equal_declaration.entitlements.all()), Decimal("0.00")), Decimal("90.00"))

        unit_declaration = self._calculated_declaration(
            reference="FPF-DIST-M20-UNITS",
            amount=Decimal("60.00"),
            basis=DistributionPolicySetting.EntitlementBasis.UNITS_HELD,
        )
        member1 = unit_declaration.entitlements.get(member=self.member_user.profile)
        member2 = unit_declaration.entitlements.get(member=self.member2_user.profile)
        self.assertGreater(member2.net_amount, member1.net_amount)
        self.assertEqual(sum((row.net_amount for row in unit_declaration.entitlements.all()), Decimal("0.00")), Decimal("60.00"))

    def test_adjustment_requires_reason_and_updates_net_before_posting(self):
        declaration = self._calculated_declaration(reference="FPF-DIST-M20-ADJUST")
        entitlement = declaration.entitlements.get(member=self.member_user.profile)

        with self.assertRaises(ValidationError):
            adjust_distribution_entitlement(entitlement, self.admin, Decimal("5.00"), "")

        adjust_distribution_entitlement(entitlement, self.admin, Decimal("5.00"), "Manual rounding approval.")
        entitlement.refresh_from_db()
        self.assertEqual(entitlement.adjustment_amount, Decimal("5.00"))
        self.assertEqual(entitlement.net_amount, entitlement.gross_amount + Decimal("5.00"))
        self.assertTrue(
            DistributionDecision.objects.filter(
                entitlement=entitlement,
                decision_type=DistributionDecision.DecisionType.ENTITLEMENT_ADJUSTED,
            ).exists()
        )

    def test_evidence_completion_and_reversal_are_auditable_correction_workflows(self):
        declaration = self._posted_declaration(reference="FPF-DIST-M20-COMPLETE")
        before_evidence_ledger = LedgerTransaction.objects.count()
        first_entitlement = declaration.entitlements.select_related("currency").first()
        evidence = upload_distribution_payment_evidence(
            declaration,
            self.admin,
            file=SimpleUploadedFile("distribution-proof.txt", b"manual off-system payment evidence"),
            evidence_data={
                "entitlement": first_entitlement,
                "evidence_type": DistributionPaymentEvidence.EvidenceType.INTERNAL_PAYMENT_NOTE,
                "amount": first_entitlement.net_amount,
                "currency": self.currency,
                "payment_date": date.today(),
                "bank_reference": "M20-EVIDENCE",
            },
        )

        self.assertEqual(LedgerTransaction.objects.count(), before_evidence_ledger)
        verify_distribution_payment_evidence(evidence, self.admin, reason="Verified test evidence.")
        for entitlement in declaration.entitlements.all():
            mark_distribution_entitlement_paid(
                entitlement,
                self.admin,
                amount=entitlement.outstanding_amount,
                evidence=evidence,
                reason="Manual payment recorded.",
            )
        complete_distribution_declaration(declaration, self.admin, reason="All entitlements paid.")
        declaration.refresh_from_db()
        self.assertEqual(declaration.status, DistributionDeclaration.Status.COMPLETED)
        self.assertTrue(
            AuditLog.objects.filter(action__in=["distribution payment evidence verified", "distribution entitlement marked paid"]).exists()
        )

        original_ledger = declaration.linked_ledger_transaction
        reverse_distribution_declaration(declaration, self.admin, "Correction test reversal.")
        declaration.refresh_from_db()
        original_ledger.refresh_from_db()
        self.assertEqual(declaration.status, DistributionDeclaration.Status.REVERSED)
        self.assertEqual(original_ledger.status, LedgerTransaction.Status.REVERSED)
        self.assertIsNotNone(declaration.linked_reversal_ledger_transaction)
        self.assertEqual(declaration.entitlements.exclude(status=DistributionEntitlement.Status.REVERSED).count(), 0)

    def test_member_visibility_and_auditor_read_only_permissions(self):
        declaration = self._posted_declaration(reference="FPF-DIST-M20-VISIBILITY")
        own = declaration.entitlements.get(member=self.member_user.profile)
        other = declaration.entitlements.get(member=self.member2_user.profile)

        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get(reverse("my_distribution_detail", args=[own.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("my_distribution_detail", args=[other.pk])).status_code, 404)

        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse("distribution_declaration_detail", args=[declaration.pk])).status_code, 200)
        response = self.client.post(reverse("distribution_declaration_approve", args=[declaration.pk]), {"reason": "Auditor should not approve."})
        self.assertEqual(response.status_code, 403)

        with self.assertRaises(PermissionDenied):
            protected_distribution_evidence_download(
                DistributionPaymentEvidence(
                    distribution_declaration=declaration,
                    member=self.member2_user.profile,
                    currency=self.currency,
                    amount=Decimal("1.00"),
                    payment_date=date.today(),
                    evidence_type=DistributionPaymentEvidence.EvidenceType.INTERNAL_PAYMENT_NOTE,
                ),
                self.member_user,
            )

    def test_month_close_checklist_and_statement_include_distribution_summary(self):
        declaration = self._posted_declaration(reference="FPF-DIST-M20-STATEMENT", amount=Decimal("90.00"))
        entitlement = declaration.entitlements.get(member=self.member_user.profile)
        checklist = refresh_month_close_checklist(self.valuation, actor=self.admin)
        self.assertGreaterEqual(checklist.distribution_period_amount, Decimal("90.00"))
        self.assertGreaterEqual(checklist.distribution_posted_not_completed_count, 1)

        snapshot = MemberMonthlySnapshot.objects.get(monthly_valuation=self.valuation, member=self.member_user.profile)
        statement = generate_statement_for_member_snapshot(snapshot, self.admin, reason="M20 statement test.")
        self.assertEqual(statement.distribution_gross_amount, entitlement.gross_amount)
        self.assertEqual(statement.distribution_net_amount, entitlement.net_amount)
        self.assertEqual(statement.distribution_outstanding_amount, entitlement.outstanding_amount)
        self.assertIn("distribution", statement.distribution_tax_note.lower())

    def test_reports_and_management_commands_run(self):
        declaration = self._declaration(reference="FPF-DIST-M20-COMMAND", amount=Decimal("45.00"))
        submit_distribution_declaration(declaration, self.admin)
        approve_distribution_declaration(declaration, self.admin, reason="Approved for command.")

        stdout = StringIO()
        call_command("calculate_distribution_entitlements", "--reference", declaration.declaration_reference, stdout=stdout)
        self.assertIn("Calculated", stdout.getvalue())

        stdout = StringIO()
        call_command("reconcile_distributions", stdout=stdout)
        self.assertIn("distribution", stdout.getvalue().lower())

        self.client.force_login(self.admin)
        response = self.client.get(reverse("distribution_reports"), {"format": "csv", "report": "declarations"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("distributions-declarations.csv", response.headers["Content-Disposition"])
