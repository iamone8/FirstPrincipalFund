from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.services import send_queued_notifications


class Command(BaseCommand):
    help = "Send queued notification messages through the configured Django email backend."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        sent = send_queued_notifications(limit=options["limit"], actor=actor)
        sent_count = sum(1 for message in sent if message.status == "sent")
        failed_count = sum(1 for message in sent if message.status == "failed")
        skipped_count = sum(1 for message in sent if message.status == "skipped")
        self.stdout.write(self.style.SUCCESS(f"Processed {len(sent)} queued notification(s). Sent: {sent_count}. Failed: {failed_count}. Skipped: {skipped_count}."))
