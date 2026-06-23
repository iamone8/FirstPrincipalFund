import json

from django.core.management.base import BaseCommand

from fund.staging_deployment import staging_deployment_status_context


class Command(BaseCommand):
    help = "Print latest staging deployment dry-run status."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        context = staging_deployment_status_context()
        summary = context["summary"]
        if options["format"] == "json":
            self.stdout.write(json.dumps(summary, indent=2, default=str))
            return
        latest = summary["latest_dry_run"]
        artifact = summary["latest_artifact"]
        self.stdout.write(f"Latest profile: {summary['latest_profile'].name if summary['latest_profile'] else 'none'}")
        self.stdout.write(f"Latest dry run: {latest.dry_run_reference if latest else 'none'}")
        self.stdout.write(f"Status: {latest.get_status_display() if latest else 'not run'}")
        self.stdout.write(f"Failed critical steps: {summary['failed_critical_steps']}")
        self.stdout.write(f"Git source status: {summary['git_source_status']['status']}")
        self.stdout.write(f"Production preflight: {summary['latest_preflight'].get_status_display() if summary['latest_preflight'] else 'none'}")
        self.stdout.write(f"Production simulation: {summary['latest_simulation'].get_status_display() if summary['latest_simulation'] else 'none'}")
        self.stdout.write(f"Latest artifact: {artifact.artifact_reference if artifact else 'none'}")
        self.stdout.write(f"Recommended next action: {summary['recommended_next_action']}")
