import json

from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.local_access_windows import local_access_window_status_context


class Command(BaseCommand):
    help = "Show current local access window status."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        context = local_access_window_status_context()
        summary = context["summary"]
        payload = {
            "profile": getattr(summary["profile"], "profile_reference", ""),
            "latest_window": getattr(summary["latest_window"], "window_reference", ""),
            "open_window": getattr(summary["open_window"], "window_reference", ""),
            "latest_preflight": getattr(summary["latest_preflight"], "run_reference", ""),
            "latest_archive": getattr(summary["latest_archive"], "archive_reference", ""),
            "critical_blockers": summary["critical_blockers"],
            "external_users_allowed": summary["external_users_allowed"],
            "recommended_next_action": summary["recommended_next_action"],
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"Active profile: {payload['profile'] or 'none'}")
            self.stdout.write(f"Latest window: {payload['latest_window'] or 'none'}")
            self.stdout.write(f"Open window: {payload['open_window'] or 'none'}")
            self.stdout.write(f"Latest preflight: {payload['latest_preflight'] or 'none'}")
            self.stdout.write(f"Evidence archive: {payload['latest_archive'] or 'none'}")
            self.stdout.write(f"Critical blockers: {payload['critical_blockers']}")
            self.stdout.write(f"External users allowed: {payload['external_users_allowed']}")
            self.stdout.write(payload["recommended_next_action"])
