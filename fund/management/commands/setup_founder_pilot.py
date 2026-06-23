from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.phase1 import setup_founder_pilot


class Command(BaseCommand):
    help = "Create or update the real 3-founder pilot structure without creating financial transactions."

    def add_arguments(self, parser):
        parser.add_argument("--fund-name", default="First Principal Fund")
        parser.add_argument("--admin-email", required=True)
        parser.add_argument("--founder-email", action="append", required=True)
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        try:
            result = setup_founder_pilot(
                fund_name=options["fund_name"],
                admin_email=options["admin_email"],
                founder_emails=options["founder_email"],
                actor=actor,
            )
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Founder pilot setup complete for {result['fund']}."))
        self.stdout.write(f"Created users: {', '.join(result['created_users']) or '-'}")
        self.stdout.write(f"Profiles: {', '.join(result['profiles'])}")
        self.stdout.write(f"Member accounts: {len(result['member_accounts'])}")
        self.stdout.write("Next steps:")
        for step in result["next_steps"]:
            self.stdout.write(f"- {step}")
