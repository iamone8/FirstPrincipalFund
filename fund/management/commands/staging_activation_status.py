import json

from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.staging_activation import staging_activation_status_context


class Command(BaseCommand):
    help = "Show current staging activation status."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        context = staging_activation_status_context()
        summary = context["summary"]
        payload = {
            "latest_profile": getattr(summary["latest_profile"], "profile_reference", ""),
            "latest_rehearsal": getattr(summary["latest_rehearsal"], "rehearsal_reference", ""),
            "latest_remote_check": getattr(summary["latest_remote_check"], "check_reference", ""),
            "latest_smoke_test": getattr(summary["latest_smoke_test"], "smoke_reference", ""),
            "latest_backup_drill": getattr(summary["latest_backup_drill"], "drill_reference", ""),
            "latest_approval": getattr(summary["latest_approval"], "approval_reference", ""),
            "failed_critical_steps": summary["failed_critical_steps"],
            "accepted_risks": summary["accepted_risks"],
            "expired_accepted_risks": summary["expired_accepted_risks"],
            "recommended_next_action": summary["recommended_next_action"],
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"Latest profile: {payload['latest_profile'] or 'none'}")
            self.stdout.write(f"Latest rehearsal: {payload['latest_rehearsal'] or 'none'}")
            self.stdout.write(f"Latest approval: {payload['latest_approval'] or 'none'}")
            self.stdout.write(f"Critical failed steps: {payload['failed_critical_steps']}")
            self.stdout.write(payload["recommended_next_action"])
