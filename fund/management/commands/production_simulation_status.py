import json

from django.core.management.base import BaseCommand

from fund.production_simulation import production_simulation_status_context


class Command(BaseCommand):
    help = "Print production simulation and local pilot sign-off status."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        context = production_simulation_status_context()
        summary = context["summary"]
        if options["format"] == "json":
            self.stdout.write(json.dumps(summary, default=str, indent=2))
            return
        latest = summary["latest_run"]
        self.stdout.write(f"Production simulation runs: {summary['run_count']}")
        self.stdout.write(f"Latest run: {latest.run_reference if latest else 'none'}")
        self.stdout.write(f"Failed checks: {summary['failed_check_count']}")
        self.stdout.write(f"Warning checks: {summary['warning_check_count']}")
        self.stdout.write(f"Sign-off packs: {summary['signoff_pack_count']} (unsigned {summary['unsigned_pack_count']})")
        self.stdout.write(f"Go/no-go: {summary['latest_go_no_go'].get_status_display() if summary['latest_go_no_go'] else 'none'}")
        self.stdout.write(f"Latest staging dry run: {summary['latest_staging_dry_run'].get_status_display() if summary.get('latest_staging_dry_run') else 'none'}")
