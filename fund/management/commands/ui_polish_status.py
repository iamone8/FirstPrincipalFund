from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.test import Client

from accounts.models import UserPreference
from fund.acceptance import run_route_permission_matrix
from fund.management.commands._operations import add_actor_argument, get_actor


class Command(BaseCommand):
    help = "Print Milestone 25(a) UI polish, search, settings, and route status."

    def add_arguments(self, parser):
        add_actor_argument(parser)

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        base_dir = Path(settings.BASE_DIR)
        css = (base_dir / "static" / "fund" / "css" / "app.css").read_text(encoding="utf-8")
        login_template = (base_dir / "templates" / "registration" / "login.html").read_text(encoding="utf-8")
        video_path = base_dir / "static" / "videos" / "login_background.mp4"

        self.stdout.write("Milestone 25(a) UI polish status")
        self.stdout.write(f"Branding: {'OK' if 'FPFund' in (base_dir / 'templates' / 'partials' / 'sidebar.html').read_text(encoding='utf-8') else 'CHECK'}")
        self.stdout.write(f"Login text removed: {'OK' if 'No public registration. Founder Admin creates users.' not in login_template else 'CHECK'}")
        self.stdout.write(f"Login card opacity: {'OK' if 'opacity: 0.9' in css else 'CHECK'}")
        self.stdout.write(f"Login auth panel colour #7D77F5: {'OK' if '.fpf-auth-panel' in css and '#7D77F5' in css else 'CHECK'}")
        self.stdout.write(f"Login background video file: {'OK' if video_path.exists() else 'MISSING'} ({video_path})")
        self.stdout.write(f"Login video markup: {'OK' if 'login_background.mp4' in login_template and 'autoplay muted loop playsinline' in login_template else 'CHECK'}")
        self.stdout.write(f"Login video fixed background: {'OK' if '.fpf-login-video-bg' in css and 'position: fixed' in css and 'object-fit: cover' in css else 'CHECK'}")
        self.stdout.write(f"Login video right-click mitigation: {'OK' if 'controlsList=\"nodownload noremoteplayback\"' in login_template and 'disablePictureInPicture' in login_template and 'pointer-events: none' in css and 'oncontextmenu=\"return false\"' in login_template else 'CHECK'}")
        self.stdout.write(f"Reduced-motion fallback: {'OK' if 'prefers-reduced-motion' in css else 'CHECK'}")
        self.stdout.write(f"Sidebar colour: {'OK' if '#7D77F5' in css else 'CHECK'}")
        self.stdout.write(f"Active sidebar white state: {'OK' if 'background: #ffffff' in css else 'CHECK'}")
        self.stdout.write(f"Clickable metric CSS: {'OK' if '.fpf-metric-card' in css else 'CHECK'}")
        self.stdout.write(f"Floating Home button CSS: {'OK' if '.fpf-floating-home' in css else 'CHECK'}")
        self.stdout.write(f"Dark theme CSS: {'OK' if 'body[data-theme=\"dark\"]' in css and '.list-group-item' in css and '.main-wrapper' in css else 'CHECK'}")

        client = Client(raise_request_exception=False, HTTP_HOST="localhost")
        login_response = client.get("/accounts/login/")
        self.stdout.write(f"/accounts/login/ status: {login_response.status_code}")
        if actor:
            client.force_login(actor)
            for path in ["/ledger/", "/phase1/", "/search/", "/modules/settings/"]:
                response = client.get(path)
                self.stdout.write(f"{path} status: {response.status_code}")
            preference, _ = UserPreference.objects.get_or_create(user=actor)
            self.stdout.write(f"Theme preference for {actor.email}: {preference.theme}")
        else:
            self.stdout.write("Theme preference: no actor found")

        route_run = run_route_permission_matrix(actor=actor)
        self.stdout.write(f"route_permission_check: {route_run.summary} ({route_run.get_status_display()})")
