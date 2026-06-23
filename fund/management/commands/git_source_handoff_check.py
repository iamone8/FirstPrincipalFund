import json

from django.core.management.base import BaseCommand, CommandError

from fund.staging_deployment import validate_git_source_handoff


class Command(BaseCommand):
    help = "Report GitHub source handoff readiness without requiring internet access."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")
        parser.add_argument("--fail-on-risk", action="store_true")

    def handle(self, *args, **options):
        result = validate_git_source_handoff()
        if options["format"] == "json":
            self.stdout.write(json.dumps(result, indent=2, default=str))
        else:
            self.stdout.write(f"Git source handoff status: {result['status']}")
            self.stdout.write(f"Branch: {result.get('branch') or 'unknown'}")
            self.stdout.write(f"Commit: {result.get('commit') or 'unknown'}")
            self.stdout.write(f"Remote: {result.get('remote_origin') or 'none'}")
            self.stdout.write(f"Working tree: {result.get('working_tree_summary')}")
            self.stdout.write(f"Forbidden tracked files: {len(result.get('forbidden_files', []))}")
            self.stdout.write(f"Large static files: {len(result.get('large_files', []))}")
            for item in result.get("failures", []):
                self.stdout.write(f"FAIL: {item}")
            for item in result.get("warnings", []):
                self.stdout.write(f"WARN: {item}")
        if options["fail_on_risk"] and result["status"] == "failed":
            raise CommandError("Git source handoff has failed-risk findings.")
