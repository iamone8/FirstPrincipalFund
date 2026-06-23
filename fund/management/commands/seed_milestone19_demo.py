from datetime import date, timedelta
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.management.commands._operations import get_actor
from fund.models import (
    Fund,
    LoanAccount,
    LoanApplication,
    LoanCollectionNote,
    LoanGuarantor,
    LoanReminderRecord,
    LoanRepaymentSchedule,
    LoanRestructureRequest,
    LoanWriteOffRequest,
    LoanPolicySetting,
    LoanProduct,
)
from fund.services import (
    accept_loan_guarantee,
    add_loan_guarantor,
    approve_loan_application,
    calculate_guarantor_exposure,
    convert_application_to_loan_account,
    create_loan_application,
    create_loan_collection_note,
    create_loan_product,
    create_loan_restructure_request,
    create_loan_writeoff_request,
    detect_loan_arrears,
    generate_loan_repayment_schedule,
    generate_loan_repayment_reminders,
    get_active_loan_risk_policy,
    submit_loan_restructure_request,
    submit_loan_application,
    submit_loan_writeoff_request,
)


class Command(BaseCommand):
    help = "Seed Milestone 19 loan arrears, guarantor exposure, restructure, and write-off demo records."

    def handle(self, *args, **options):
        call_command("seed_milestone18_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        actor = get_actor()
        fund = Fund.objects.filter(name="First Principal Fund").select_related("base_currency").first()
        if fund is None or actor is None:
            self.stdout.write(self.style.WARNING("Fund or Founder Admin demo user missing; run seed_demo first."))
            return

        policy = get_active_loan_risk_policy(fund)
        policy.arrears_detection_enabled = True
        policy.grace_period_days = 0
        policy.warning_after_days_overdue = 1
        policy.high_risk_after_days_overdue = 30
        policy.critical_after_days_overdue = 60
        policy.default_watch_after_days_overdue = 90
        policy.send_repayment_due_reminders = True
        policy.send_overdue_reminders = True
        policy.notify_guarantors_on_overdue = False
        policy.require_governance_for_restructure = False
        policy.require_governance_for_writeoff = False
        policy.require_backup_before_writeoff_posting = False
        policy.block_month_close_on_critical_loan_arrears = False
        policy.include_arrears_in_member_statement = True
        policy.updated_by = actor
        policy.save()

        account = (
            LoanAccount.objects.filter(fund=fund, status=LoanAccount.Status.ACTIVE)
            .select_related("currency", "member__user")
            .order_by("created_at")
            .first()
        )
        if account is None:
            account = (
                LoanAccount.objects.filter(fund=fund)
                .exclude(status__in=[LoanAccount.Status.CANCELLED, LoanAccount.Status.REVERSED])
                .select_related("currency", "member__user")
                .order_by("created_at")
                .first()
            )
            if account is not None:
                account.status = LoanAccount.Status.ACTIVE
                account.save(update_fields=["status"])
        if account is None:
            product, _ = LoanProduct.objects.update_or_create(
                product_reference="FPF-LPROD-M19-DEMO",
                defaults={
                    "fund": fund,
                    "name": "Milestone 19 Demo Loan",
                    "status": LoanProduct.Status.ACTIVE,
                    "description": "Demo loan product for Milestone 19 loan controls.",
                    "minimum_amount": Decimal("50.00"),
                    "maximum_amount": Decimal("1000.00"),
                    "currency": fund.base_currency,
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
            member_account = fund.member_accounts.select_related("member__user").first()
            guarantor_account = fund.member_accounts.select_related("member__user").exclude(pk=getattr(member_account, "pk", None)).first()
            if member_account is None or guarantor_account is None:
                self.stdout.write(self.style.WARNING("No active demo members were available for a loan-control seed."))
                return
            application = create_loan_application(
                member=member_account.member,
                actor=actor,
                loan_product=product,
                requested_amount=Decimal("300.00"),
                currency=fund.base_currency,
                requested_term_months=3,
                proposed_purpose="Milestone 19 fallback demo loan.",
                repayment_source="Manual/off-system demo repayment source.",
            )
            submit_loan_application(application, actor)
            guarantor = add_loan_guarantor(
                application,
                guarantor_member=guarantor_account.member,
                actor=actor,
                guaranteed_amount=Decimal("300.00"),
            )
            accept_loan_guarantee(guarantor, guarantor_account.member.user, "Accepted for Milestone 19 fallback demo.")
            approve_loan_application(application, actor, reason="Milestone 19 fallback demo approval.")
            account = convert_application_to_loan_account(application, actor)
            account.status = LoanAccount.Status.ACTIVE
            account.save(update_fields=["status"])
        if not account.repayment_schedules.exists():
            generate_loan_repayment_schedule(account, actor=actor)

        schedule = (
            account.repayment_schedules.exclude(
                status__in=[
                    LoanRepaymentSchedule.Status.PAID,
                    LoanRepaymentSchedule.Status.CANCELLED,
                    LoanRepaymentSchedule.Status.WAIVED,
                ]
            )
            .order_by("installment_number")
            .first()
        )
        if schedule:
            schedule.due_date = date.today() - timedelta(days=45)
            if schedule.total_paid < schedule.total_due:
                schedule.status = LoanRepaymentSchedule.Status.OVERDUE
            schedule.save(update_fields=["due_date", "status", "updated_at"])

        result = detect_loan_arrears(fund=fund, as_of_date=date.today(), actor=actor)
        exposures = calculate_guarantor_exposure(account, actor=actor)
        reminders = generate_loan_repayment_reminders(as_of_date=date.today(), actor=actor)

        if not LoanCollectionNote.objects.filter(loan_account=account, note_text__icontains="Milestone 19 demo").exists():
            create_loan_collection_note(
                account,
                actor,
                {
                    "note_type": LoanCollectionNote.NoteType.BORROWER_CONTACT,
                    "visibility": LoanCollectionNote.Visibility.AUDITOR_VISIBLE,
                    "contact_date": date.today(),
                    "note_text": "Milestone 19 demo collection note. Repayments remain manual/off-system.",
                },
            )

        if not LoanRestructureRequest.objects.filter(loan_account=account, reason__icontains="Milestone 19 demo").exists():
            restructure = create_loan_restructure_request(
                account,
                actor,
                {
                    "request_type": LoanRestructureRequest.RequestType.PAYMENT_PLAN,
                    "reason": "Milestone 19 demo restructure request for arrears control testing.",
                    "borrower_notes": "Demo only.",
                    "proposed_term_months": 4,
                    "proposed_next_due_date": date.today() + timedelta(days=14),
                    "proposed_installment_amount": Decimal("75.00"),
                    "proposed_notes": "Manual review required before implementation.",
                },
            )
            submit_loan_restructure_request(restructure, actor)

        if not LoanWriteOffRequest.objects.filter(loan_account=account, reason__icontains="Milestone 19 demo").exists():
            writeoff_type = LoanWriteOffRequest.WriteOffType.PARTIAL_INTEREST
            principal_writeoff = Decimal("0.00")
            interest_writeoff = min(account.outstanding_interest, Decimal("10.00"))
            if interest_writeoff <= Decimal("0.00"):
                writeoff_type = LoanWriteOffRequest.WriteOffType.PARTIAL_PRINCIPAL
                principal_writeoff = min(account.outstanding_principal, Decimal("10.00"))
            writeoff = create_loan_writeoff_request(
                account,
                actor,
                {
                    "writeoff_type": writeoff_type,
                    "requested_principal_writeoff": principal_writeoff,
                    "requested_interest_writeoff": interest_writeoff,
                    "reason": "Milestone 19 demo write-off request for control workflow testing.",
                    "evidence_summary": "Demo evidence summary only. No automatic ledger posting.",
                },
            )
            if writeoff.requested_total_writeoff > Decimal("0.00"):
                submit_loan_writeoff_request(writeoff, actor)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded Milestone 19 demo data. Arrears: {len(result['records'])}, resolved: {len(result['resolved'])}, exposures: {len(exposures)}, reminders: {len(reminders)}."
            )
        )
