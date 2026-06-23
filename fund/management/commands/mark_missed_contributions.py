from datetime import datetime

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.models import Fund
from fund.services import mark_overdue_schedules


class Command(BaseCommand):
    help = "Mark overdue pending or partial contribution schedules as missed."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", dest="as_of", default=None, help="As-of date in YYYY-MM-DD format.")
        parser.add_argument("--actor", default="founder.admin@firstprincipalfund.local")

    def handle(self, *args, **options):
        as_of = timezone.localdate()
        if options["as_of"]:
            as_of = datetime.fromisoformat(options["as_of"]).date()
        fund = Fund.objects.get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.filter(email=options["actor"]).first()
        marked = mark_overdue_schedules(fund, as_of, actor=actor)
        self.stdout.write(self.style.SUCCESS(f"Marked {len(marked)} contribution schedule(s) as missed."))
