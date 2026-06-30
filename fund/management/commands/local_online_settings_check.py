import json

from django.core.management.base import BaseCommand

from fund.local_access_windows import local_online_settings_check_payload


class Command(BaseCommand):
    help = "Check local-online settings for Cloudflare Tunnel access-window mode."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        payload = local_online_settings_check_payload()
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
            return
        self.stdout.write(f"Local-online settings: {payload['status']}")
        self.stdout.write(f"Critical failures: {payload['critical_failures']}")
        self.stdout.write(f"High warnings: {payload['high_warnings']}")
        self.stdout.write(f"Hostname: {payload['hostname']}")
        self.stdout.write(f"Tunnel: {payload['tunnel_name']}")
        self.stdout.write(f"Access app: {payload['access_application_name']}")
