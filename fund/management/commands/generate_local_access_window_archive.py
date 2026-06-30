import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import LocalAccessWindow
from fund.local_access_windows import generate_local_access_window_archive


class Command(BaseCommand):
    help = "Generate a protected local access window evidence archive."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--window", default="")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        window = LocalAccessWindow.objects.filter(window_reference=options["window"]).first() if options["window"] else LocalAccessWindow.objects.first()
        if window is None:
            call_command("seed_milestone31_demo", actor_email=options["actor_email"], verbosity=0)
            window = LocalAccessWindow.objects.first()
        archive = generate_local_access_window_archive(window, actor=actor)
        payload = {"reference": archive.archive_reference, "window": window.window_reference, "filename": archive.archive_filename, "path": archive.archive_file.name, "checksum": archive.checksum, "size": archive.size_bytes}
        self.stdout.write(json.dumps(payload, indent=2, default=str) if options["format"] == "json" else f"{archive.archive_filename}: {archive.checksum}")
