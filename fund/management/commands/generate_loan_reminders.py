from datetime import date

from django.core.management.base import BaseCommand

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.services import generate_loan_repayment_reminders


class Command(BaseCommand):
    help = "Generate due and overdue loan repayment reminders without rolling back financial workflows on notification failure."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", dest="as_of", help="Reminder date in YYYY-MM-DD format.")
        add_actor_argument(parser)

    def handle(self, *args, **options):
        as_of_date = date.fromisoformat(options["as_of"]) if options.get("as_of") else date.today()
        reminders = generate_loan_repayment_reminders(as_of_date=as_of_date, actor=get_actor(options.get("actor_email")))
        self.stdout.write(self.style.SUCCESS(f"Generated {len(reminders)} loan reminder record(s)."))
