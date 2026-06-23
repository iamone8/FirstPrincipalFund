import json

from django.core.management.base import BaseCommand, CommandError

from fund.staging_deployment import check_staging_env_template


class Command(BaseCommand):
    help = "Validate staging/production env example templates."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")
        parser.add_argument("--fail-on-risk", action="store_true")

    def handle(self, *args, **options):
        result = check_staging_env_template()
        if options["format"] == "json":
            self.stdout.write(json.dumps(result, indent=2, default=str))
        else:
            self.stdout.write(f"Staging env template status: {result['status']}")
            for item in result.get("failures", []):
                self.stdout.write(f"FAIL: {item}")
            for item in result.get("warnings", []):
                self.stdout.write(f"WARN: {item}")
        if options["fail_on_risk"] and result["status"] == "failed":
            raise CommandError("Staging env template check failed.")
