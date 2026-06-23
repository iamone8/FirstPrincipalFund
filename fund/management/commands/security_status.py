from django.core.management.base import BaseCommand

from accounts.views import security_status_context


class Command(BaseCommand):
    help = "Print First Principal Fund security hardening status."

    def handle(self, *args, **options):
        status = security_status_context()
        self.stdout.write(f"DEBUG: {status['debug']}")
        self.stdout.write(f"Database backend: {status['database_backend']}")
        self.stdout.write(f"Allowed hosts: {', '.join(status['allowed_hosts']) or '-'}")
        self.stdout.write(f"Session cookie secure: {status['session_cookie_secure']}")
        self.stdout.write(f"CSRF cookie secure: {status['csrf_cookie_secure']}")
        self.stdout.write(f"HTTPS redirect: {status['secure_ssl_redirect']}")
        self.stdout.write(f"Require privileged 2FA: {status['policy'].require_2fa_for_privileged_roles}")
        self.stdout.write(f"Development 2FA bypass: {status['development_bypass']}")
        self.stdout.write(f"Privileged users without 2FA: {status['missing_2fa_count']}")
        self.stdout.write(f"Secure media downloads: {status['secure_media_downloads']}")
        if status["warnings"]:
            self.stdout.write("Warnings:")
            for warning in status["warnings"]:
                self.stdout.write(f"- {warning}")
        else:
            self.stdout.write("Warnings: none")
