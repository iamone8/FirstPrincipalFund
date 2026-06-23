from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_date

from fund.models import Fund, InvestmentRiskCheck
from fund.services import run_investment_risk_review


class Command(BaseCommand):
    help = "Run investment allocation and risk policy checks."

    def add_arguments(self, parser):
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--review-type", default="ad_hoc")
        parser.add_argument("--as-of", dest="as_of", default=None)
        parser.add_argument("--fail-on-critical", action="store_true")

    def handle(self, *args, **options):
        fund = Fund.objects.get(name=options["fund"])
        as_of_date = parse_date(options["as_of"]) if options["as_of"] else None
        if options["as_of"] and as_of_date is None:
            raise CommandError("--as-of must be in YYYY-MM-DD format.")
        review = run_investment_risk_review(
            fund,
            actor=None,
            review_type=options["review_type"],
            as_of_date=as_of_date,
        )
        self.stdout.write(self.style.SUCCESS(review.summary))
        if options["fail_on_critical"]:
            critical = InvestmentRiskCheck.objects.filter(
                fund=fund,
                severity=InvestmentRiskCheck.Severity.CRITICAL,
                status__in=[InvestmentRiskCheck.Status.OPEN, InvestmentRiskCheck.Status.ACKNOWLEDGED],
            ).count()
            if critical:
                raise CommandError(f"{critical} unresolved critical investment risk(s).")
