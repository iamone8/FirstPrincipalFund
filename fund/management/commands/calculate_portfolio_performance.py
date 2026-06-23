from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_date

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import Fund, PerformanceDataWarning, PortfolioPerformancePeriod
from fund.services import (
    calculate_portfolio_performance,
    create_performance_period,
    publish_performance_period,
    review_performance_period,
)


class Command(BaseCommand):
    help = "Create and calculate a portfolio performance period from approved internal data."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", required=True)
        parser.add_argument("--start", required=True)
        parser.add_argument("--end", required=True)
        parser.add_argument("--period-type", default=PortfolioPerformancePeriod.PeriodType.MONTHLY, choices=[choice[0] for choice in PortfolioPerformancePeriod.PeriodType.choices])
        parser.add_argument("--review", action="store_true")
        parser.add_argument("--publish", action="store_true")
        parser.add_argument("--force-draft-recalculate", action="store_true")
        parser.add_argument("--accept-critical-warnings", action="store_true")
        parser.add_argument("--reason", default="")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError(f"Actor {options['actor_email']} was not found.")
        start_date = parse_date(options["start"])
        end_date = parse_date(options["end"])
        if start_date is None or end_date is None:
            raise CommandError("Dates must use YYYY-MM-DD format.")
        fund = Fund.objects.get(name=options["fund"])
        period = (
            PortfolioPerformancePeriod.objects.filter(
                fund=fund,
                start_date=start_date,
                end_date=end_date,
                period_type=options["period_type"],
            )
            .exclude(status__in=[PortfolioPerformancePeriod.Status.PUBLISHED, PortfolioPerformancePeriod.Status.ARCHIVED])
            .order_by("-created_at")
            .first()
        )
        if period is None:
            period = create_performance_period(
                fund=fund,
                actor=actor,
                period_type=options["period_type"],
                start_date=start_date,
                end_date=end_date,
                notes="Created by calculate_portfolio_performance command.",
            )
        elif period.status != PortfolioPerformancePeriod.Status.DRAFT and not options["force_draft_recalculate"]:
            self.stdout.write(self.style.WARNING(f"Using existing {period.period_reference}; pass --force-draft-recalculate to recalculate non-draft periods."))

        if period.status == PortfolioPerformancePeriod.Status.DRAFT or options["force_draft_recalculate"]:
            period = calculate_portfolio_performance(period, actor)
        elif period.status == PortfolioPerformancePeriod.Status.CALCULATED:
            self.stdout.write(f"{period.period_reference} is already calculated.")

        if options["review"] or options["publish"]:
            if period.status == PortfolioPerformancePeriod.Status.CALCULATED:
                period = review_performance_period(period, actor, notes=options["reason"] or "Reviewed from calculate_portfolio_performance command.")
        if options["publish"]:
            critical = period.warnings.filter(severity=PerformanceDataWarning.Severity.CRITICAL, accepted_at__isnull=True)
            if critical.exists() and not options["accept_critical_warnings"]:
                raise CommandError("Critical warnings block publication. Use --accept-critical-warnings with --reason to publish intentionally.")
            period = publish_performance_period(
                period,
                actor,
                reason=options["reason"],
                accept_critical_warnings=options["accept_critical_warnings"],
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"{period.period_reference}: {period.get_status_display()} | "
                f"return={period.total_return_amount} | unit_return={period.unit_price_return_percent or '-'}%"
            )
        )
        for warning in period.warnings.all():
            self.stdout.write(f"{warning.severity}: {warning.get_warning_type_display()} - {warning.message}")
