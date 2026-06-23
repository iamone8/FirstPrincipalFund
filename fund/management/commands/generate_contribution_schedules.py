from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.models import Fund
from fund.services import generate_monthly_contribution_schedules


class Command(BaseCommand):
    help = "Generate monthly contribution schedules for active members."

    def add_arguments(self, parser):
        today = timezone.localdate()
        parser.add_argument("--year", type=int, default=today.year)
        parser.add_argument("--month", type=int, default=today.month)
        parser.add_argument("--generated-by", default="founder.admin@firstprincipalfund.local")

    def handle(self, *args, **options):
        fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.filter(email=options["generated_by"]).first()
        result = generate_monthly_contribution_schedules(
            fund,
            options["year"],
            options["month"],
            actor,
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Generated {len(result['created'])} schedule(s); {len(result['existing'])} already existed."
            )
        )
