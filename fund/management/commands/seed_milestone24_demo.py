from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.acceptance import start_acceptance_pack, update_acceptance_case_status
from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import AcceptanceTestCase, AcceptanceTestPack


class Command(BaseCommand):
    help = "Seed Milestone 24 demo acceptance, clean pilot, route matrix, and dashboard-visible data."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        call_command("seed_demo", verbosity=0)
        actor = actor or get_actor(options["actor_email"])
        call_command("seed_notification_templates", verbosity=0)
        call_command("seed_acceptance_packs", actor_email=options["actor_email"], verbosity=0)
        call_command("seed_clean_pilot_dataset", actor_email=options["actor_email"], dry_run=False, verbosity=0)
        pack = AcceptanceTestPack.objects.filter(pack_type=AcceptanceTestPack.PackType.END_TO_END).first()
        if pack and not pack.runs.exists():
            start_acceptance_pack(pack, actor)
        case = AcceptanceTestCase.objects.filter(acceptance_pack=pack, severity=AcceptanceTestCase.Severity.CRITICAL).first() if pack else None
        if case and case.status == AcceptanceTestCase.Status.NOT_STARTED:
            update_acceptance_case_status(case, actor, AcceptanceTestCase.Status.BLOCKED, reason="Milestone 24 demo blocked case for dashboard visibility.")
        call_command("route_permission_check", actor_email=options["actor_email"], format="text", verbosity=0)
        self.stdout.write(self.style.SUCCESS("Seeded Milestone 24 demo data."))
