from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from fund.models import Fund, MonthlyValuation
from fund.services import publish_statements_for_month


class Command(BaseCommand):
    help = "Publish generated member monthly statements for a closed monthly valuation."

    def add_arguments(self, parser):
        today = timezone.localdate()
        parser.add_argument("--year", type=int, default=today.year)
        parser.add_argument("--month", type=int, default=today.month)
        parser.add_argument("--actor", default="founder.admin@firstprincipalfund.local")

    def handle(self, *args, **options):
        fund = Fund.objects.get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.get(email=options["actor"])
        valuation = (
            MonthlyValuation.objects.filter(
                fund=fund,
                year=options["year"],
                month=options["month"],
                close_status=MonthlyValuation.CloseStatus.CLOSED,
            )
            .order_by("-created_at")
            .first()
        )
        if valuation is None:
            raise CommandError("No closed monthly valuation found for the requested year/month.")
        statements = publish_statements_for_month(valuation, actor)
        self.stdout.write(
            self.style.SUCCESS(
                f"Published {len(statements)} statement(s) for {valuation.year}-{valuation.month:02d}."
            )
        )
