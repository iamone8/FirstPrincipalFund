import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import LocalAccessWindow
from fund.local_access_windows import run_local_access_window_preflight


class Command(BaseCommand):
    help = "Run local access window preflight without starting Cloudflare Tunnel."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--window", default="")
        parser.add_argument("--format", choices=["text", "json"], default="text")
        parser.add_argument("--fail-on-critical", action="store_true")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        window = LocalAccessWindow.objects.filter(window_reference=options["window"]).first() if options["window"] else LocalAccessWindow.objects.first()
        if window is None:
            call_command("seed_milestone31_demo", actor_email=options["actor_email"], verbosity=0)
            window = LocalAccessWindow.objects.first()
        preflight = run_local_access_window_preflight(window, actor=actor)
        payload = {"reference": preflight.run_reference, "window": window.window_reference, "status": preflight.status, "critical": preflight.critical_failures, "high": preflight.high_warnings, "tunnel_started_by_app": False}
        if options["fail_on_critical"] and preflight.critical_failures:
            raise CommandError(json.dumps(payload, default=str))
        self.stdout.write(json.dumps(payload, indent=2, default=str) if options["format"] == "json" else f"{preflight.run_reference}: {preflight.get_status_display()} critical={preflight.critical_failures} high={preflight.high_warnings}")
