import json

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import StagingReadinessPack
from fund.staging_readiness import create_staging_readiness_pack, generate_staging_readiness_pack


class Command(BaseCommand):
    help = "Create or generate a staging readiness pack and optional protected evidence archive."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--title", default="Staging Readiness Handoff Pack")
        parser.add_argument("--pack-reference", default="")
        parser.add_argument("--generate-archive", action="store_true")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        call_command("seed_demo", verbosity=0)
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor user not found.")
        pack = None
        if options["pack_reference"]:
            pack = StagingReadinessPack.objects.filter(pack_reference=options["pack_reference"]).first()
            if pack is None:
                raise CommandError("Readiness pack not found.")
        if pack is None:
            pack = StagingReadinessPack.objects.filter(title=options["title"]).first()
        if pack is None:
            pack = create_staging_readiness_pack(actor, title=options["title"])
        pack = generate_staging_readiness_pack(pack, actor=actor, generate_archive=options["generate_archive"])
        payload = {
            "pack_reference": pack.pack_reference,
            "status": pack.status,
            "open_critical_count": pack.open_critical_count,
            "open_high_count": pack.open_high_count,
            "accepted_risk_count": pack.accepted_risk_count,
            "evidence_archive": pack.evidence_archive_filename,
            "checksum": pack.evidence_archive_checksum_sha256,
        }
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"{pack.pack_reference}: {pack.get_status_display()}")
            self.stdout.write(f"Open critical: {pack.open_critical_count}")
            self.stdout.write(f"Open high: {pack.open_high_count}")
            self.stdout.write(f"Accepted risks: {pack.accepted_risk_count}")
            if pack.evidence_archive:
                self.stdout.write(f"Evidence archive: {pack.evidence_archive.name}")

