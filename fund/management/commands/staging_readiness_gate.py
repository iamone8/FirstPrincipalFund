import json

from django.core.management.base import BaseCommand, CommandError

from fund.staging_readiness import run_staging_readiness_gate


class Command(BaseCommand):
    help = "Run the staging readiness gate using persisted readiness records."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")
        parser.add_argument("--fail-on-critical", action="store_true")

    def handle(self, *args, **options):
        result = run_staging_readiness_gate(fail_on_critical=options["fail_on_critical"])
        if options["format"] == "json":
            self.stdout.write(json.dumps(result, indent=2, default=str))
        else:
            self.stdout.write(f"Staging readiness gate: {result['status']}")
            self.stdout.write(f"Open critical: {result['open_critical_count']}")
            self.stdout.write(f"Open high: {result['open_high_count']}")
            self.stdout.write(f"Accepted risks: {result['accepted_risk_count']}")
            self.stdout.write(f"Recommended next action: {result['recommended_next_action']}")
        if options["fail_on_critical"] and result["open_critical_count"]:
            raise CommandError(f"Staging readiness gate failed with {result['open_critical_count']} open critical blocker(s).")

