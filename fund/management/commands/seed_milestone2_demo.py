from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import MemberProfile
from fund.models import Fund, LedgerTransaction
from fund.services import create_contribution_transaction


class Command(BaseCommand):
    help = "Seed sample Milestone 2 ledger contributions and unit transactions."

    def add_arguments(self, parser):
        parser.add_argument("--amount", default="100.00", help="Contribution amount for each founder member.")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        amount = Decimal(options["amount"])
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.get(email="founder.admin@firstprincipalfund.local")
        profiles = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).select_related("user").order_by("membership_number")

        created_count = 0
        for profile in profiles:
            reference = f"DEMO-M2-{profile.membership_number}"
            if LedgerTransaction.objects.filter(transaction_reference=reference).exists():
                continue
            create_contribution_transaction(
                fund=fund,
                member=profile,
                amount=amount,
                transaction_date=timezone.localdate(),
                created_by=actor,
                description=f"Milestone 2 demo contribution for {profile.user.get_full_name() or profile.user.email}",
                transaction_reference=reference,
            )
            created_count += 1

        self.stdout.write(self.style.SUCCESS(f"Seeded {created_count} Milestone 2 contribution transaction(s)."))
