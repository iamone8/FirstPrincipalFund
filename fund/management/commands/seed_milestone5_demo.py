from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.models import Fund
from fund.services import mark_checklist_items_reviewed, prepare_monthly_valuation


class Command(BaseCommand):
    help = "Seed Milestone 5 demo monthly valuation, checklist, and member snapshots."

    def handle(self, *args, **options):
        call_command("seed_milestone4_demo", verbosity=0)
        today = timezone.localdate()
        fund = Fund.objects.get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.get(email="founder.admin@firstprincipalfund.local")
        valuation = prepare_monthly_valuation(fund, today.year, today.month, actor)
        mark_checklist_items_reviewed(
            valuation,
            actor,
            ledger_reviewed=True,
            audit_log_reviewed=True,
            notes="Milestone 5 demo review marks.",
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded Milestone 5 demo valuation {valuation.year}-{valuation.month:02d} with snapshots and checklist."
            )
        )
