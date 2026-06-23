from django.core.management import call_command
from django.core.management.base import BaseCommand

from fund.management.commands._operations import get_actor
from fund.models import (
    DocumentAcknowledgement,
    Fund,
    MemberMonthlyStatement,
    NotificationMessage,
    NotificationPolicySetting,
    PortfolioPerformancePeriod,
    WithdrawalRequest,
)
from fund.services import (
    notify_backup_or_operations_warning,
    notify_governance_acknowledgement_required,
    notify_onboarding_application_status,
    notify_performance_report_published,
    notify_statement_published,
    notify_withdrawal_request_status,
    queue_created_notification,
)


class Command(BaseCommand):
    help = "Seed Milestone 17 notification and email workflow demo records."

    def handle(self, *args, **options):
        call_command("seed_milestone16_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        actor = get_actor()
        fund = Fund.objects.filter(name="First Principal Fund").select_related("base_currency").first()
        if fund is None or actor is None:
            self.stdout.write(self.style.WARNING("Fund or Founder Admin demo user missing; run seed_demo first."))
            return

        NotificationPolicySetting.objects.update_or_create(
            fund=None,
            defaults={
                "email_sending_enabled": True,
                "development_email_mode": True,
                "default_from_email": "no-reply@firstprincipalfund.local",
                "admin_alert_email": actor.email,
                "max_email_retries": 3,
                "suppress_duplicate_event_within_minutes": 30,
            },
        )

        member = fund.member_accounts.select_related("member__user").first()
        queued = 0
        if member:
            queue_created_notification(
                event_type="general_notice",
                recipient_user=member.member.user,
                context={"message": "Milestone 17 notification workflow demo message."},
                actor=actor,
            )
            queued += 1

        statement = MemberMonthlyStatement.objects.filter(status=MemberMonthlyStatement.Status.PUBLISHED).select_related("member__user", "fund").first()
        if statement:
            notify_statement_published(statement, actor=actor)
            queued += 1

        withdrawal = WithdrawalRequest.objects.select_related("member__user", "fund").exclude(status=WithdrawalRequest.Status.DRAFT).first()
        if withdrawal:
            notify_withdrawal_request_status(withdrawal, actor=actor)
            queued += 1

        acknowledgement = DocumentAcknowledgement.objects.select_related("member__user", "document").filter(
            status__in=[DocumentAcknowledgement.Status.PENDING, DocumentAcknowledgement.Status.OVERDUE]
        ).first()
        if acknowledgement:
            notify_governance_acknowledgement_required(acknowledgement, actor=actor)
            queued += 1

        application = getattr(member.member.user, "membership_applications", None).first() if member else None
        if application:
            notify_onboarding_application_status(application, actor=actor)
            queued += 1

        period = PortfolioPerformancePeriod.objects.filter(status=PortfolioPerformancePeriod.Status.PUBLISHED).first()
        if period:
            notify_performance_report_published(period, actor=actor)
            queued += 1

        notify_backup_or_operations_warning(
            "operations_warning",
            context={"warning": "Milestone 17 demo operations alert. No action required."},
            actor=actor,
        )
        queued += 1

        NotificationMessage.objects.update_or_create(
            message_reference="FPF-NOTIF-DEMO-FAILED",
            defaults={
                "event_type": "operations_warning",
                "channel": NotificationMessage.Channel.EMAIL,
                "recipient_user": actor,
                "recipient_email": actor.email,
                "recipient_name": actor.get_full_name() or actor.email,
                "subject": "Demo failed notification",
                "body_text": "This failed message is used to test retry handling.",
                "status": NotificationMessage.Status.FAILED,
                "priority": NotificationMessage.Priority.NORMAL,
                "failure_reason": "Demo failure for retry workflow.",
                "retry_count": 0,
                "max_retries": 3,
                "created_by": actor,
            },
        )

        self.stdout.write(self.style.SUCCESS(f"Seeded Milestone 17 notification demo data. Queued/skipped attempts: {queued}."))
