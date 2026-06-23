from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.models import Fund
from fund.services import mark_checklist_items_reviewed, prepare_monthly_valuation


class Command(BaseCommand):
    help = "Prepare or refresh a monthly valuation and month-close checklist."

    def add_arguments(self, parser):
        today = timezone.localdate()
        parser.add_argument("--year", type=int, default=today.year)
        parser.add_argument("--month", type=int, default=today.month)
        parser.add_argument("--actor", default="founder.admin@firstprincipalfund.local")
        parser.add_argument("--mark-reviewed", action="store_true", help="Mark ledger and audit log checklist items reviewed.")

    def handle(self, *args, **options):
        fund = Fund.objects.get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.get(email=options["actor"])
        valuation = prepare_monthly_valuation(fund, options["year"], options["month"], actor)
        if options["mark_reviewed"]:
            mark_checklist_items_reviewed(
                valuation,
                actor,
                ledger_reviewed=True,
                audit_log_reviewed=True,
                notes="Marked reviewed from prepare_monthly_close command.",
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Prepared monthly valuation {valuation.year}-{valuation.month:02d} with status {valuation.get_close_status_display()}."
            )
        )
