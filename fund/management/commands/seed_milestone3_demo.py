from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import MemberProfile
from fund.models import ContributionSchedule, Fund, LedgerTransaction
from fund.services import generate_monthly_contribution_schedules, link_contribution_to_schedule, create_contribution_transaction


class Command(BaseCommand):
    help = "Seed Milestone 3 demo contribution schedules and linked contribution payments."

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        today = timezone.localdate()
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.get(email="founder.admin@firstprincipalfund.local")
        generate_monthly_contribution_schedules(fund, today.year, today.month, actor)
        profiles = list(
            MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE)
            .select_related("user")
            .order_by("membership_number")[:3]
        )

        payments = [
            (profiles[0], Decimal("100.00"), "DEMO-M3-PAID"),
            (profiles[1], Decimal("40.00"), "DEMO-M3-PARTIAL"),
        ]
        created = 0
        for profile, amount, reference in payments:
            schedule = ContributionSchedule.objects.get(
                fund=fund,
                member=profile,
                due_month__year=today.year,
                due_month__month=today.month,
            )
            ledger_transaction = LedgerTransaction.objects.filter(transaction_reference=reference).first()
            if ledger_transaction is None:
                ledger_transaction = create_contribution_transaction(
                    fund=fund,
                    member=profile,
                    amount=amount,
                    transaction_date=today,
                    created_by=actor,
                    description=f"Milestone 3 demo contribution for {profile.user.email}",
                    transaction_reference=reference,
                )
                created += 1
            link_contribution_to_schedule(ledger_transaction, schedule, actor=actor)

        self.stdout.write(self.style.SUCCESS(f"Seeded Milestone 3 demo schedules with {created} new payment(s)."))
