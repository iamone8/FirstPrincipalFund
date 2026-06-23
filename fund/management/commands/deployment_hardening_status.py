import json

from django.core.management.base import BaseCommand

from fund.deployment_hardening import deployment_hardening_status_context


class Command(BaseCommand):
    help = "Print latest deployment hardening status."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        context = deployment_hardening_status_context()
        summary = context["summary"]
        if options["format"] == "json":
            self.stdout.write(json.dumps(summary, indent=2, default=str))
            return
        latest = summary["latest_preflight"]
        self.stdout.write(f"Latest preflight: {latest.check_reference if latest else 'none'}")
        self.stdout.write(f"Status: {latest.get_status_display() if latest else 'not run'}")
        self.stdout.write(f"Failed critical items: {summary['failed_critical_items']}")
        self.stdout.write(f"Failed items: {summary['failed_items']}")
        self.stdout.write(f"Warning items: {summary['warning_items']}")
        self.stdout.write(f"Production settings summary: {summary['production_settings']['status']}")
        self.stdout.write(f"Healthcheck: {summary['health']['status']}")
        self.stdout.write(f"Latest staging dry run: {summary['latest_staging_dry_run'].get_status_display() if summary.get('latest_staging_dry_run') else 'none'}")
        self.stdout.write("Recommended next action: run production_preflight and resolve critical failed items before staging deployment.")
