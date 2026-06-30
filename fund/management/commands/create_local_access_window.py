import json
from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import CloudflareAccessEvidence, LocalHostingProfile
from fund.local_access_windows import create_local_access_window, create_local_hosting_profile


class Command(BaseCommand):
    help = "Create a planned local access window."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--title", default="Planned Local Access Window")
        parser.add_argument("--hours", type=int, default=2)
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Founder Admin actor not found.")
        profile = LocalHostingProfile.objects.first() or create_local_hosting_profile(actor, {})
        evidence = CloudflareAccessEvidence.objects.filter(profile=profile).first()
        start = timezone.now() + timedelta(hours=1)
        window = create_local_access_window(
            actor,
            profile,
            {"title": options["title"], "planned_start_at": start, "planned_end_at": start + timedelta(hours=options["hours"]), "cloudflare_access_evidence": evidence},
        )
        payload = {"reference": window.window_reference, "status": window.status, "profile": profile.profile_reference}
        self.stdout.write(json.dumps(payload, indent=2) if options["format"] == "json" else f"{window.window_reference}: {window.get_status_display()}")
