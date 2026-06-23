from datetime import date, timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.management.commands._operations import get_actor
from fund.models import (
    Currency,
    Fund,
    LoanAccount,
    LoanApplication,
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
    create_loan_repayment,
    generate_loan_repayment_schedule,
    get_active_loan_policy,
    post_loan_disbursement,
    post_loan_repayment,
    review_loan_application,
    submit_loan_application,
    upload_loan_disbursement_evidence,
    verify_loan_disbursement_evidence,
)


class Command(BaseCommand):
    help = "Seed Milestone 18 loan module demo records."

    def handle(self, *args, **options):
        call_command("seed_milestone17_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        actor = get_actor()
        fund = Fund.objects.filter(name="First Principal Fund").select_related("base_currency").first()
        if fund is None or actor is None:
            self.stdout.write(self.style.WARNING("Fund or Founder Admin demo user missing; run seed_demo first."))
            return

        policy = get_active_loan_policy(fund)
        policy.allow_loans = True
        policy.require_guarantors = True
        policy.minimum_guarantors = 1
        policy.maximum_active_loans_per_member = 2
        policy.maximum_loan_amount_percent_of_member_value = Decimal("100.0000")
        policy.maximum_loan_amount_absolute = Decimal("2500.00")
        policy.minimum_membership_months = 0
        policy.require_no_overdue_contributions = False
        policy.require_current_governance_acknowledgements = False
        policy.require_backup_before_disbursement_posting = False
        policy.interest_enabled = True
        policy.default_interest_rate_percent = Decimal("5.0000")
        policy.interest_method = LoanPolicySetting.InterestMethod.FLAT
        policy.default_term_months = 6
        policy.updated_by = actor
        policy.save()

        currency = Currency.objects.get(code="GBP")
        product, _ = LoanProduct.objects.update_or_create(
            product_reference="FPF-LPROD-DEMO-001",
            defaults={
                "fund": fund,
                "name": "Founder Short Term Loan",
                "status": LoanProduct.Status.ACTIVE,
                "description": "Demo loan product for Milestone 18.",
                "minimum_amount": Decimal("100.00"),
                "maximum_amount": Decimal("2500.00"),
                "currency": currency,
                "interest_rate_percent": Decimal("5.0000"),
                "interest_method": LoanPolicySetting.InterestMethod.FLAT,
                "minimum_term_months": 1,
                "maximum_term_months": 6,
                "repayment_frequency": LoanPolicySetting.RepaymentFrequency.MONTHLY,
                "requires_guarantors": True,
                "minimum_guarantors": 1,
                "created_by": actor,
            },
        )

        member = fund.member_accounts.select_related("member__user").first().member
        guarantor_member = fund.member_accounts.select_related("member__user").exclude(member=member).first().member
        account = LoanAccount.objects.filter(loan_application__proposed_purpose__icontains="Milestone 18 demo loan").first()
        if account is None:
            application = LoanApplication.objects.filter(
                applicant_member=member,
                loan_product=product,
                proposed_purpose__icontains="Milestone 18 demo loan",
            ).first()
            if application is None:
                application = create_loan_application(
                    member=member,
                    actor=actor,
                    loan_product=product,
                    requested_amount="600.00",
                    currency=currency,
                    requested_term_months=6,
                    proposed_purpose="Milestone 18 demo loan for manual workflow testing.",
                    repayment_source="Member salary/off-system repayment.",
                )
            if application.status == LoanApplication.Status.DRAFT:
                submit_loan_application(application, actor)
            guarantor = LoanGuarantor.objects.filter(loan_application=application, guarantor_member=guarantor_member).first()
            if guarantor is None:
                guarantor = add_loan_guarantor(
                    application,
                    guarantor_member=guarantor_member,
                    actor=actor,
                    guaranteed_amount="600.00",
                    notes="Demo guarantee request.",
                )
            if guarantor.status == LoanGuarantor.Status.INVITED:
                accept_loan_guarantee(guarantor, guarantor_member.user, "I accept this demo guarantee.")
            if application.status in {LoanApplication.Status.SUBMITTED, LoanApplication.Status.GUARANTOR_REVIEW, LoanApplication.Status.INFO_REQUESTED}:
                review_loan_application(application, actor, notes="Demo treasurer/founder review.")
            application.refresh_from_db()
            if application.status == LoanApplication.Status.UNDER_REVIEW:
                approve_loan_application(application, actor, reason="Demo approval.")
            application.refresh_from_db()
            if application.status == LoanApplication.Status.APPROVED:
                account = convert_application_to_loan_account(application, actor, notes="Demo account conversion.")

        if account and account.status != LoanAccount.Status.REVERSED:
            if not account.disbursement_evidence.exists():
                evidence = upload_loan_disbursement_evidence(
                    account,
                    actor,
                    evidence_type=LoanDisbursementEvidence.EvidenceType.INTERNAL_DISBURSEMENT_NOTE,
                    file=ContentFile(b"Milestone 18 demo disbursement evidence.", name="loan-demo-evidence.txt"),
                    amount=account.principal_amount,
                    currency=account.currency,
                    disbursement_date=date.today(),
                    bank_reference="DEMO-LOAN-DISB",
                    payee_name=account.user.get_full_name() or account.user.email,
                    payee_account_reference="****1234",
                    notes="Demo evidence only. No payment sent by the app.",
                )
                verify_loan_disbursement_evidence(evidence, actor, notes="Demo evidence verified.")
            if account.status != LoanAccount.Status.ACTIVE and not account.linked_disbursement_ledger_transaction_id:
                post_loan_disbursement(account, actor)
                account.refresh_from_db()
            generate_loan_repayment_schedule(account, actor=actor)
            if account.status == LoanAccount.Status.ACTIVE and not account.repayments.filter(status=LoanRepayment.Status.POSTED).exists():
                schedule = account.repayment_schedules.order_by("installment_number").first()
                repayment = create_loan_repayment(
                    account,
                    actor=actor,
                    amount=schedule.total_due if schedule else "105.00",
                    repayment_date=date.today() + timedelta(days=7),
                    repayment_schedule=schedule,
                    notes="Demo repayment draft.",
                )
                post_loan_repayment(repayment, actor)

        self.stdout.write(self.style.SUCCESS("Seeded Milestone 18 loan demo data."))
