from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError

from fund.models import (
    AssetPerformanceRecord,
    InvestmentAsset,
    MemberPerformanceSummary,
    PerformanceDataWarning,
    PortfolioPerformancePeriod,
)
from fund.services import get_unit_price_return


class Command(BaseCommand):
    help = "Run a read-only performance report consistency check."

    def add_arguments(self, parser):
        parser.add_argument("--fail-on-issues", action="store_true", help="Exit with an error when issues are found.")

    def handle(self, *args, **options):
        issues = []
        for period in PortfolioPerformancePeriod.objects.select_related("fund"):
            if not period.asset_records.exists():
                issues.append((period.period_reference, "No asset performance records exist."))
            if not period.member_summaries.exists():
                issues.append((period.period_reference, "No member performance summaries exist."))
            if period.status == PortfolioPerformancePeriod.Status.PUBLISHED and period.warnings.filter(severity=PerformanceDataWarning.Severity.CRITICAL, accepted_at__isnull=True).exists():
                issues.append((period.period_reference, "Published period has unaccepted critical warnings."))
            if period.warnings.filter(
                warning_type__in=[
                    PerformanceDataWarning.WarningType.MISSING_OPENING_MONTHLY_VALUATION,
                    PerformanceDataWarning.WarningType.MISSING_CLOSING_MONTHLY_VALUATION,
                ]
            ).exists():
                issues.append((period.period_reference, "Period was calculated with missing monthly valuation warning(s)."))
            _, _, expected_return = get_unit_price_return(period.fund, period.start_date, period.end_date)
            if expected_return is not None and period.unit_price_return_percent is not None and abs(expected_return - period.unit_price_return_percent) > Decimal("0.0001"):
                issues.append((period.period_reference, "Unit price return does not match closed monthly valuation data."))

        missing_members = MemberPerformanceSummary.objects.filter(member__isnull=True)
        for summary in missing_members:
            issues.append((summary.pk, "Member performance summary is missing a member."))

        inactive_assets = AssetPerformanceRecord.objects.filter(
            asset__status__in=[
                InvestmentAsset.Status.EXITED,
                InvestmentAsset.Status.SUSPENDED,
                InvestmentAsset.Status.WRITTEN_OFF,
            ]
        )
        for record in inactive_assets:
            issues.append((record.performance_period.period_reference, f"Asset record includes inactive asset {record.asset.name}."))

        if not issues:
            self.stdout.write(self.style.SUCCESS("Performance report reconciliation passed with no issues."))
            return
        for reference, message in issues:
            self.stdout.write(f"{reference}: {message}")
        summary = f"Performance report reconciliation found {len(issues)} issue(s)."
        if options["fail_on_issues"]:
            raise CommandError(summary)
        self.stdout.write(self.style.WARNING(summary))
