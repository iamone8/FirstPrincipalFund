import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.staging_readiness import create_source_handoff_snapshot


class Command(BaseCommand):
    help = "Create a persistent source handoff snapshot for staging readiness."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--format", choices=["text", "json"], default="text")
        parser.add_argument("--fail-on-risk", action="store_true")
        parser.add_argument("--notes", default="")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        snapshot = create_source_handoff_snapshot(actor=actor, notes=options["notes"])
        payload = {
            "snapshot_reference": snapshot.snapshot_reference,
            "status": snapshot.status,
            "branch_name": snapshot.branch_name,
            "commit_hash": snapshot.commit_hash,
            "github_remote_detected": snapshot.github_remote_detected,
            "working_tree_clean": snapshot.working_tree_clean,
            "forbidden_tracked_files_count": snapshot.forbidden_tracked_files_count,
            "large_static_files_count": snapshot.large_static_files_count,
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"{snapshot.snapshot_reference}: {snapshot.get_status_display()}")
            self.stdout.write(f"Branch: {snapshot.branch_name or 'unknown'}")
            self.stdout.write(f"Commit: {snapshot.commit_hash or 'unknown'}")
            self.stdout.write(f"Forbidden tracked files: {snapshot.forbidden_tracked_files_count}")
            self.stdout.write(f"Large static files: {snapshot.large_static_files_count}")
        if options["fail_on_risk"] and snapshot.status == snapshot.Status.FAILED:
            raise CommandError("Source handoff snapshot failed.")

