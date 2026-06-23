from django.conf import settings
from django.core.management.base import BaseCommand

from fund.models import NotificationEventLog, NotificationMessage, NotificationTemplate
from fund.services import get_notification_policy


class Command(BaseCommand):
    help = "Show notification/email configuration and queue status."

    def handle(self, *args, **options):
        policy = get_notification_policy()
        self.stdout.write(f"Email backend: {settings.EMAIL_BACKEND}")
        self.stdout.write(f"Default from email: {getattr(settings, 'DEFAULT_FROM_EMAIL', '')}")
        self.stdout.write(f"App base URL: {getattr(settings, 'APP_BASE_URL', '')}")
        self.stdout.write(f"Policy email sending enabled: {policy.email_sending_enabled}")
        self.stdout.write(f"Policy development email mode: {policy.development_email_mode}")
        self.stdout.write(f"Queued messages: {NotificationMessage.objects.filter(status=NotificationMessage.Status.QUEUED).count()}")
        self.stdout.write(f"Failed messages: {NotificationMessage.objects.filter(status=NotificationMessage.Status.FAILED).count()}")
        self.stdout.write(f"Sent messages: {NotificationMessage.objects.filter(status=NotificationMessage.Status.SENT).count()}")
        self.stdout.write(f"Active templates: {NotificationTemplate.objects.filter(status=NotificationTemplate.Status.ACTIVE).count()}")
        self.stdout.write(f"Event logs: {NotificationEventLog.objects.count()}")
