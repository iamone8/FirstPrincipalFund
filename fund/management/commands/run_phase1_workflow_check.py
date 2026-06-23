from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.phase1 import run_phase1_workflow_check


class Command(BaseCommand):
    help = "Run a read-only Phase 1 workflow readiness check and print PASS/WARN/FAIL summary."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        result = run_phase1_workflow_check(actor=actor)
        self.stdout.write(f"PASS: {result['PASS']}")
        self.stdout.write(f"WARN: {result['WARN']}")
        self.stdout.write(f"FAIL: {result['FAIL']}")
        for check in result["checks"]:
            self.stdout.write(f"{check['status']}: {check['title']} - {check['detail']}")
