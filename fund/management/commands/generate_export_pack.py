from django.core.management.base import BaseCommand, CommandError

from accounts.models import MemberProfile
from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import ExportPack, Fund, ReportingPeriod
from fund.reporting import create_export_pack, generate_export_pack


class Command(BaseCommand):
    help = "Create and generate a protected reporting export pack."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--fund", default="First Principal Fund")
        parser.add_argument("--period-reference")
        parser.add_argument("--pack-reference", help="Generate an existing pack by reference.")
        parser.add_argument("--pack-type", default=ExportPack.PackType.ACCOUNTANT_PACK, choices=[choice[0] for choice in ExportPack.PackType.choices])
        parser.add_argument("--title", default="")
        parser.add_argument("--member-email", help="Required for member packs when creating a new pack.")
        parser.add_argument("--include-sensitive-evidence", action="store_true")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor was not found.")
        fund = Fund.objects.filter(name=options["fund"]).first()
        if fund is None:
            raise CommandError("Fund was not found.")

        if options.get("pack_reference"):
            pack = ExportPack.objects.get(pack_reference=options["pack_reference"], fund=fund)
        else:
            queryset = ReportingPeriod.objects.filter(fund=fund)
            if options.get("period_reference"):
                queryset = queryset.filter(period_reference=options["period_reference"])
            period = queryset.first()
            if period is None:
                raise CommandError("Reporting period was not found.")
            filters = {}
            if options["pack_type"] == ExportPack.PackType.MEMBER_PACK:
                if not options.get("member_email"):
                    raise CommandError("--member-email is required for member packs.")
                member = MemberProfile.objects.get(user__email=options["member_email"])
                filters["member_id"] = member.pk
            pack = create_export_pack(
                period,
                actor,
                options["pack_type"],
                title=options["title"],
                filters=filters,
                includes_sensitive_evidence=options["include_sensitive_evidence"],
            )

        pack = generate_export_pack(pack, actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Generated export pack {pack.pack_reference}: {pack.file}"))
