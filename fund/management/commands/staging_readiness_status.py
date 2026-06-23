import json

from django.core.management.base import BaseCommand

from fund.staging_readiness import get_staging_readiness_dashboard_summary


class Command(BaseCommand):
    help = "Print current staging readiness status."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        summary = get_staging_readiness_dashboard_summary()
        if options["format"] == "json":
            self.stdout.write(json.dumps(summary, indent=2, default=str))
            return
        latest_pack = summary["latest_pack"]
        latest_snapshot = summary["latest_source_snapshot"]
        self.stdout.write(f"Latest pack: {latest_pack.pack_reference if latest_pack else 'none'}")
        self.stdout.write(f"Pack status: {latest_pack.get_status_display() if latest_pack else 'not generated'}")
        self.stdout.write(f"Latest source snapshot: {latest_snapshot.snapshot_reference if latest_snapshot else 'none'}")
        self.stdout.write(f"Open critical: {summary['open_critical_count']}")
        self.stdout.write(f"Open high: {summary['open_high_count']}")
        self.stdout.write(f"Accepted risks: {summary['accepted_risk_count']}")
        self.stdout.write(f"Gate: {summary['readiness_gate']['status']}")
        self.stdout.write(f"Recommended next action: {summary['recommended_next_action']}")

