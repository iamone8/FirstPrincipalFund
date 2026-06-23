from datetime import datetime, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from fund.management.commands._operations import add_actor_argument, get_actor
from fund.models import (
    BackupRecord,
    ContributionSchedule,
    DocumentAcknowledgement,
    Fund,
    InvestmentAsset,
    InvestmentRiskCheck,
    InvestmentValuation,
    NotificationMessage,
)
from fund.services import (
    notify_backup_or_operations_warning,
    notify_governance_acknowledgement_required,
    notify_investment_risk_review_required,
    notify_investment_valuation_required,
    notification_app_url,
    queue_created_notification,
    get_notification_policy,
)


class Command(BaseCommand):
    help = "Queue due and overdue notification reminders for existing records."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--as-of", help="Reminder date in YYYY-MM-DD format. Defaults to today.")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        as_of = timezone.localdate()
        if options.get("as_of"):
            as_of = datetime.strptime(options["as_of"], "%Y-%m-%d").date()
        policy = get_notification_policy()
        due_end = as_of + timedelta(days=policy.reminder_default_days_before_due)
        count = 0

        schedules = ContributionSchedule.objects.filter(
            status__in=[
                ContributionSchedule.Status.PENDING,
                ContributionSchedule.Status.PARTIAL,
                ContributionSchedule.Status.MISSED,
            ],
            amount_outstanding__gt=0,
        ).select_related("member__user", "currency")
        for schedule in schedules.filter(due_date__gte=as_of, due_date__lte=due_end):
            queue_created_notification(
                event_type="contribution_due",
                recipient_user=schedule.member.user,
                context={
                    "amount": f"{schedule.currency.code} {schedule.amount_outstanding}",
                    "due_date": schedule.due_date,
                    "contribution_url": notification_app_url("/my/contributions/"),
                },
                related_object=schedule,
                actor=actor,
            )
            count += 1
        for schedule in schedules.filter(due_date__lt=as_of):
            queue_created_notification(
                event_type="contribution_overdue",
                recipient_user=schedule.member.user,
                context={
                    "amount": f"{schedule.currency.code} {schedule.amount_outstanding}",
                    "due_date": schedule.due_date,
                    "contribution_url": notification_app_url("/my/contributions/"),
                },
                related_object=schedule,
                actor=actor,
                priority=NotificationMessage.Priority.HIGH,
            )
            count += 1

        acknowledgements = DocumentAcknowledgement.objects.filter(
            status__in=[DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE],
            due_date__isnull=False,
            due_date__lte=due_end,
        ).select_related("member__user", "document")
        for acknowledgement in acknowledgements:
            notify_governance_acknowledgement_required(acknowledgement, actor=actor)
            count += 1

        latest_backup = BackupRecord.objects.filter(
            status__in=[
                BackupRecord.Status.COMPLETED,
                BackupRecord.Status.VERIFIED,
                BackupRecord.Status.RESTORED_TESTED,
            ]
        ).order_by("-created_at").first()
        stale_cutoff = timezone.now() - timedelta(hours=getattr(policy, "backup_alert_if_older_than_hours", 24))
        if latest_backup is None or latest_backup.created_at < stale_cutoff:
            notify_backup_or_operations_warning(
                "backup_stale",
                context={"warning": "No recent completed backup was found for the configured reminder window."},
                actor=actor,
            )
            count += 1

        active_assets = InvestmentAsset.objects.filter(status=InvestmentAsset.Status.ACTIVE)
        stale_valuation_date = as_of - timedelta(days=31)
        for asset in active_assets:
            latest_valuation = InvestmentValuation.objects.filter(
                asset=asset,
                status=InvestmentValuation.Status.APPROVED,
            ).order_by("-valuation_date").first()
            if latest_valuation is None or latest_valuation.valuation_date < stale_valuation_date:
                notify_investment_valuation_required(asset, actor=actor)
                count += 1

        open_risks = InvestmentRiskCheck.objects.filter(
            status=InvestmentRiskCheck.Status.OPEN,
            severity__in=[InvestmentRiskCheck.Severity.HIGH, InvestmentRiskCheck.Severity.CRITICAL],
        ).select_related("fund")[:25]
        seen_funds = set()
        for risk in open_risks:
            fund_id = risk.fund_id or (Fund.objects.first().pk if Fund.objects.exists() else None)
            if fund_id in seen_funds:
                continue
            seen_funds.add(fund_id)
            notify_investment_risk_review_required(risk, actor=actor)
            count += 1

        self.stdout.write(self.style.SUCCESS(f"Queued or suppressed {count} reminder notification attempt(s) as of {as_of}."))
