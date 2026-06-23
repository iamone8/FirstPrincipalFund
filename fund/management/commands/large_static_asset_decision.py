import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.staging_readiness import LARGE_STATIC_DECISIONS, check_large_static_asset_decision


class Command(BaseCommand):
    help = "Record the explicit large login-background-video handling decision."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--decision", choices=sorted(LARGE_STATIC_DECISIONS), required=False)
        parser.add_argument("--reason", default="")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        blocker = check_large_static_asset_decision(actor=actor, decision=options["decision"], reason=options["reason"])
        payload = {
            "blocker_reference": blocker.blocker_reference,
            "status": blocker.status,
            "severity": blocker.severity,
            "evidence_reference": blocker.evidence_reference,
            "remediation_result": blocker.remediation_result,
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"{blocker.blocker_reference}: {blocker.get_status_display()}")
            self.stdout.write(f"Severity: {blocker.get_severity_display()}")
            self.stdout.write(f"Evidence: {blocker.evidence_reference or 'pending'}")

