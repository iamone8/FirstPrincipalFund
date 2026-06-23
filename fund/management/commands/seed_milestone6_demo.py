from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.models import Fund, MemberMonthlyStatement, MonthlyValuation
from fund.services import (
    close_month,
    generate_statement_for_member_snapshot,
    mark_checklist_items_reviewed,
    prepare_monthly_valuation,
    publish_statement,
)


class Command(BaseCommand):
    help = "Seed Milestone 6 demo closed valuation, statements, and one published statement."

    def handle(self, *args, **options):
        call_command("seed_milestone4_demo", verbosity=0)
        today = timezone.localdate()
        fund = Fund.objects.get(name="First Principal Fund")
        User = get_user_model()
        actor = User.objects.get(email="founder.admin@firstprincipalfund.local")
        valuation = (
            MonthlyValuation.objects.filter(fund=fund, year=today.year, month=today.month)
            .exclude(close_status=MonthlyValuation.CloseStatus.CANCELLED)
            .first()
        )
        if valuation is None:
            valuation = prepare_monthly_valuation(fund, today.year, today.month, actor)
            mark_checklist_items_reviewed(
                valuation,
                actor,
                ledger_reviewed=True,
                audit_log_reviewed=True,
                notes="Milestone 6 demo review marks.",
            )
        if valuation.close_status != MonthlyValuation.CloseStatus.CLOSED:
            valuation = close_month(
                valuation,
                actor,
                override=True,
                reason="Milestone 6 demo close with approved checklist warnings.",
            )

        for snapshot in valuation.member_snapshots.select_related("member__user", "fund", "monthly_valuation"):
            active_statement = snapshot.statements.exclude(status=MemberMonthlyStatement.Status.VOIDED).first()
            if active_statement is None:
                generate_statement_for_member_snapshot(snapshot, actor, reason="Milestone 6 demo statement")

        published_statement = MemberMonthlyStatement.objects.filter(
            monthly_valuation=valuation,
            status=MemberMonthlyStatement.Status.PUBLISHED,
        ).first()
        if published_statement is None:
            statement_to_publish = (
                MemberMonthlyStatement.objects.filter(
                    monthly_valuation=valuation,
                    status=MemberMonthlyStatement.Status.GENERATED,
                )
                .order_by("member__membership_number")
                .first()
            )
            if statement_to_publish is not None:
                publish_statement(statement_to_publish, actor)

        generated_count = MemberMonthlyStatement.objects.filter(monthly_valuation=valuation).exclude(
            status=MemberMonthlyStatement.Status.VOIDED
        ).count()
        published_count = MemberMonthlyStatement.objects.filter(
            monthly_valuation=valuation,
            status=MemberMonthlyStatement.Status.PUBLISHED,
        ).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded Milestone 6 demo for {valuation.year}-{valuation.month:02d}: "
                f"{generated_count} active statement(s), {published_count} published."
            )
        )
