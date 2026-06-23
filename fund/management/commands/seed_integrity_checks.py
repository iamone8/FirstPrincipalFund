from django.core.management.base import BaseCommand, CommandError

from fund.integrity import seed_integrity_check_definitions
from fund.management.commands._operations import add_actor_argument, get_actor


class Command(BaseCommand):
    help = "Seed idempotent Integrity Center check definitions."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        if actor is None:
            raise CommandError("Actor was not found.")
        definitions = seed_integrity_check_definitions(actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(definitions)} integrity check definition(s)."))
