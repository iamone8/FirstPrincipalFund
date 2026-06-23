from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.services import retry_failed_notifications


class Command(BaseCommand):
    help = "Retry failed notification messages that have retry attempts remaining."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        processed = retry_failed_notifications(limit=options["limit"], actor=actor)
        sent_count = sum(1 for message in processed if message.status == "sent")
        failed_count = sum(1 for message in processed if message.status == "failed")
        self.stdout.write(self.style.SUCCESS(f"Retried {len(processed)} notification(s). Sent: {sent_count}. Failed: {failed_count}."))
