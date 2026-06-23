import json

from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.staging_readiness import scan_staging_readiness_blockers


class Command(BaseCommand):
    help = "Scan staging readiness blockers without mutating financial source records."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--format", choices=["text", "json"], default="text")
        parser.add_argument("--fail-on-critical", action="store_true")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        result = scan_staging_readiness_blockers(actor=actor)
        if options["format"] == "json":
            self.stdout.write(json.dumps(result, indent=2, default=str))
        else:
            self.stdout.write("Staging readiness scan complete.")
            self.stdout.write(f"Open critical: {result['open_critical_count']}")
            self.stdout.write(f"Open high: {result['open_high_count']}")
            self.stdout.write(f"Open total: {result['open_total_count']}")
            self.stdout.write(f"Accepted risks: {result['accepted_risk_count']}")
            for reference in result["created_or_open_references"]:
                self.stdout.write(f"BLOCKER: {reference}")
        if options["fail_on_critical"] and result["open_critical_count"]:
            raise CommandError(f"Staging readiness has {result['open_critical_count']} open critical blocker(s).")

