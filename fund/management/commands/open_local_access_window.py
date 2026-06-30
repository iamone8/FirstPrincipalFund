import json

from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import LocalAccessWindow
from fund.local_access_windows import open_local_access_window


class Command(BaseCommand):
    help = "Mark a local access window open after manual Cloudflare Tunnel running confirmation."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--window", default="")
        parser.add_argument("--confirm-tunnel-running", action="store_true")
        parser.add_argument("--reason", default="Manual Cloudflare Tunnel running confirmation recorded.")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        window = LocalAccessWindow.objects.filter(window_reference=options["window"]).first() if options["window"] else LocalAccessWindow.objects.first()
        if window is None:
            raise CommandError("No local access window exists.")
        window = open_local_access_window(window, actor, manual_tunnel_running_confirmed=options["confirm_tunnel_running"], reason=options["reason"])
        payload = {"reference": window.window_reference, "status": window.status, "tunnel_running_confirmed": window.tunnel_running_confirmed, "tunnel_started_by_app": False}
        self.stdout.write(json.dumps(payload, indent=2) if options["format"] == "json" else f"{window.window_reference}: {window.get_status_display()} tunnel_started_by_app=False")
