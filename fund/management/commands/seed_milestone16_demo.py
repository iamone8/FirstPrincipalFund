from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.management.commands._operations import get_actor
from fund.models import Fund, MonthlyValuation, PerformanceDataWarning, PortfolioPerformancePeriod
from fund.services import (
    calculate_portfolio_performance,
    create_performance_period,
    publish_performance_period,
    review_performance_period,
)


class Command(BaseCommand):
    help = "Seed Milestone 16 portfolio performance reporting demo records."

    def _period_dates(self, fund):
        closed = list(
            MonthlyValuation.objects.filter(
                fund=fund,
                close_status=MonthlyValuation.CloseStatus.CLOSED,
            ).order_by("period_end")
        )
        if not closed:
            return None, None
        if len(closed) == 1:
            return closed[0].period_end, closed[0].period_end
        return closed[-2].period_end, closed[-1].period_end

    def _find_or_create(self, fund, actor, label, period_type, start_date, end_date):
        period = PortfolioPerformancePeriod.objects.filter(fund=fund, notes__icontains=label).order_by("-created_at").first()
        if period is not None:
            return period, False
        period = create_performance_period(
            fund=fund,
            actor=actor,
            period_type=period_type,
            start_date=start_date,
            end_date=end_date,
            notes=label,
        )
        return period, True

    def handle(self, *args, **options):
        call_command("seed_milestone15_demo", verbosity=0)
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        actor = get_actor()
        if actor is None:
            self.stdout.write(self.style.WARNING("Founder Admin demo user was not found; skipping Milestone 16 seed."))
            return

        start_date, end_date = self._period_dates(fund)
        if start_date is None:
            self.stdout.write(self.style.WARNING("No closed monthly valuation exists. Run month close before seeding published performance demos."))
            return

        calculated, _ = self._find_or_create(
            fund,
            actor,
            "Milestone 16 demo calculated draft period.",
            PortfolioPerformancePeriod.PeriodType.MONTHLY,
            start_date,
            end_date,
        )
        if calculated.status in {PortfolioPerformancePeriod.Status.DRAFT, PortfolioPerformancePeriod.Status.CALCULATED, PortfolioPerformancePeriod.Status.REVIEWED}:
            calculated = calculate_portfolio_performance(calculated, actor)

        publishable, _ = self._find_or_create(
            fund,
            actor,
            "Milestone 16 demo reviewed or published period.",
            PortfolioPerformancePeriod.PeriodType.MONTHLY,
            start_date,
            end_date,
        )
        if publishable.status in {PortfolioPerformancePeriod.Status.DRAFT, PortfolioPerformancePeriod.Status.CALCULATED, PortfolioPerformancePeriod.Status.REVIEWED}:
            publishable = calculate_portfolio_performance(publishable, actor)
            if publishable.status == PortfolioPerformancePeriod.Status.CALCULATED:
                publishable = review_performance_period(publishable, actor, notes="Milestone 16 demo review.")
            critical_warnings = publishable.warnings.filter(severity=PerformanceDataWarning.Severity.CRITICAL, accepted_at__isnull=True)
            if not critical_warnings.exists():
                publishable = publish_performance_period(publishable, actor, reason="Milestone 16 demo publication.")

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded Milestone 16 performance demo data. "
                f"Calculated: {calculated.period_reference} ({calculated.status}). "
                f"Review/publication candidate: {publishable.period_reference} ({publishable.status})."
            )
        )
