from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from fund.models import Fund, MonthlyValuation
from fund.services import close_month as close_month_service, prepare_monthly_valuation


class Command(BaseCommand):
    help = "Close a prepared monthly valuation."

    def add_arguments(self, parser):
        today = timezone.localdate()
        parser.add_argument("--year", type=int, default=today.year)
        parser.add_argument("--month", type=int, default=today.month)
        parser.add_argument("--actor", default="founder.admin@firstprincipalfund.local")
        parser.add_argument("--reason", default="")
        parser.add_argument("--override", action="store_true")

    def handle(self, *args, **options):
        if options["override"] and not options["reason"].strip():
            raise CommandError("--override requires --reason.")
        fund = Fund.objects.get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.get(email=options["actor"])
        valuation = (
            MonthlyValuation.objects.filter(fund=fund, year=options["year"], month=options["month"])
            .exclude(close_status=MonthlyValuation.CloseStatus.CANCELLED)
            .first()
        )
        if valuation is None:
            valuation = prepare_monthly_valuation(fund, options["year"], options["month"], actor)
        valuation = close_month_service(
            valuation,
            actor,
            reason=options["reason"],
            override=options["override"],
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Closed monthly valuation {valuation.year}-{valuation.month:02d} at NAV {valuation.closing_nav} and unit price {valuation.closing_unit_price}."
            )
        )
