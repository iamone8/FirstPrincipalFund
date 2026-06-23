from django.core.management.base import BaseCommand

from fund.services import reconcile_withdrawal_executions


class Command(BaseCommand):
    help = "Run read-only integrity checks for withdrawal execution records."

    def add_arguments(self, parser):
        parser.add_argument("--fail-on-issues", action="store_true", help="Exit with an error if issues are found.")

    def handle(self, *args, **options):
        issues = reconcile_withdrawal_executions()
        self.stdout.write(f"Withdrawal execution issue count: {len(issues)}")
        for reference, message in issues:
            self.stdout.write(f"- {reference}: {message}")
        if issues and options["fail_on_issues"]:
            self.stderr.write(self.style.ERROR("Withdrawal execution reconciliation found issues."))
            raise SystemExit(1)
        if not issues:
            self.stdout.write(self.style.SUCCESS("Withdrawal execution reconciliation passed."))
