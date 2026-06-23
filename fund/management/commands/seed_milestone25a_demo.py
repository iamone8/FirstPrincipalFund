from calendar import monthrange
from datetime import date
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.acceptance import seed_acceptance_packs
from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, MonthlyValuation


class Command(BaseCommand):
    help = "Seed Milestone 25(a) UI polish acceptance cases and demo NAV chart data."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        seed_acceptance_packs(actor=actor, fund=fund)

        created_valuations = 0
        if not MonthlyValuation.objects.filter(fund=fund, close_status=MonthlyValuation.CloseStatus.CLOSED).exists():
            demo_rows = [
                (2026, 1, Decimal("10000.00"), Decimal("1.000000")),
                (2026, 2, Decimal("11250.00"), Decimal("1.015000")),
                (2026, 3, Decimal("12680.00"), Decimal("1.028500")),
            ]
            for year, month, closing_nav, unit_price in demo_rows:
                if MonthlyValuation.objects.filter(fund=fund, year=year, month=month).exclude(close_status=MonthlyValuation.CloseStatus.CANCELLED).exists():
                    continue
                MonthlyValuation.objects.create(
                    fund=fund,
                    year=year,
                    month=month,
                    period_start=date(year, month, 1),
                    period_end=date(year, month, monthrange(year, month)[1]),
                    opening_nav=closing_nav - Decimal("1000.00"),
                    total_contributions=Decimal("1000.00"),
                    total_expenses=Decimal("0.00"),
                    total_income=Decimal("0.00"),
                    total_adjustments=Decimal("0.00"),
                    closing_nav=closing_nav,
                    opening_units=Decimal("10000.000000"),
                    units_issued=Decimal("1000.000000"),
                    closing_units=Decimal("11000.000000"),
                    opening_unit_price=Decimal("1.000000"),
                    closing_unit_price=unit_price,
                    close_status=MonthlyValuation.CloseStatus.CLOSED,
                    prepared_by=actor,
                    reviewed_by=actor,
                    approved_by=actor,
                    prepared_at=timezone.now(),
                    reviewed_at=timezone.now(),
                    closed_at=timezone.now(),
                    close_notes="Milestone 25(a) local demo NAV chart data.",
                )
                created_valuations += 1

        call_command("route_permission_check", actor_email=options["actor_email"], format="text", verbosity=0)
        self.stdout.write(self.style.SUCCESS(f"Seeded Milestone 25(a) demo data. Closed valuations created: {created_valuations}"))
