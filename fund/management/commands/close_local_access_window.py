import json

from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import LocalAccessWindow
from fund.local_access_windows import close_local_access_window


class Command(BaseCommand):
    help = "Close a local access window after manual Cloudflare Tunnel stop confirmation."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--window", default="")
        parser.add_argument("--confirm-tunnel-stopped", action="store_true")
        parser.add_argument("--incidents-reviewed", action="store_true")
        parser.add_argument("--reason", default="Manual Cloudflare Tunnel stopped confirmation and closure review recorded.")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        window = LocalAccessWindow.objects.filter(window_reference=options["window"]).first() if options["window"] else LocalAccessWindow.objects.first()
        if window is None:
            raise CommandError("No local access window exists.")
        window = close_local_access_window(window, actor, manual_tunnel_stopped_confirmed=options["confirm_tunnel_stopped"], incidents_reviewed=options["incidents_reviewed"], reason=options["reason"])
        payload = {"reference": window.window_reference, "status": window.status, "tunnel_stopped_confirmed": window.tunnel_stopped_confirmed, "incidents_reviewed": window.incidents_reviewed}
        self.stdout.write(json.dumps(payload, indent=2) if options["format"] == "json" else f"{window.window_reference}: {window.get_status_display()}")
