from datetime import date
from decimal import Decimal
from io import StringIO
from pathlib import Path
import re

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role, UserPreference
from fund.models import Fund, MonthlyValuation, RoutePermissionCheckRun
from fund.services import get_member_account_summary


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone25aUiPolishTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m25a@firstprincipalfund.local", "Auditor", "FPF-M25A-A")
        cls.closed_valuation = MonthlyValuation.objects.create(
            fund=cls.fund,
            year=2026,
            month=4,
            period_start=date(2026, 4, 1),
            period_end=date(2026, 4, 30),
            opening_nav=Decimal("12000.00"),
            closing_nav=Decimal("12345.67"),
            opening_units=Decimal("10000.000000"),
            closing_units=Decimal("10000.000000"),
            opening_unit_price=Decimal("1.000000"),
            closing_unit_price=Decimal("1.234567"),
            close_status=MonthlyValuation.CloseStatus.CLOSED,
            prepared_by=cls.admin,
            reviewed_by=cls.admin,
            approved_by=cls.admin,
            prepared_at=timezone.now(),
            reviewed_at=timezone.now(),
            closed_at=timezone.now(),
        )

    @classmethod
    def _create_profile_user(cls, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = cls.User.objects.create_user(
            email=email,
            username=email.split("@")[0],
            password="Founders!2026",
            first_name=role_name,
            last_name="User",
        )
        MemberProfile.objects.create(
            user=user,
            membership_number=membership_number,
            role=role,
            status=MemberProfile.Status.ACTIVE,
            default_currency=cls.fund.base_currency,
            date_joined_fund=timezone.localdate(),
        )
        return user

    def test_login_polish_and_background_video(self):
        response = self.client.get(reverse("login"))
        html = response.content.decode()
        self.assertContains(response, "static/videos/login_background.mp4")
        self.assertContains(response, "autoplay")
        self.assertContains(response, "loop")
        self.assertContains(response, "muted")
        self.assertContains(response, "playsinline")
        self.assertContains(response, 'controlsList="nodownload noremoteplayback"')
        self.assertContains(response, "disablePictureInPicture")
        self.assertContains(response, 'oncontextmenu="return false"')
        video_tag = re.search(r"<video[^>]+>", html).group(0)
        self.assertIsNone(re.search(r"\scontrols(=|\s|>)", video_tag))
        self.assertNotContains(response, "No public registration. Founder Admin creates users.")
        self.assertTrue(Path("static/videos/login_background.mp4").exists())
        css = Path("static/fund/css/app.css").read_text(encoding="utf-8")
        self.assertIn("opacity: 0.9", css)
        self.assertIn(".auth-page .auth-left-wrapper.fpf-auth-panel", css)
        self.assertIn("background: #7D77F5 !important", css)
        self.assertIn("position: fixed", css)
        self.assertIn("width: 100vw", css)
        self.assertIn("height: 100vh", css)
        self.assertIn("object-fit: cover", css)
        self.assertIn("pointer-events: none", css)
        self.assertIn("z-index: 3", css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertLess(html.index("fpf-login-video-bg"), html.index("fpf-login-card"))
        self.assertNotIn("https://", html)

    def test_sidebar_branding_and_member_hides_staff_modules(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "images/brand/fpf_logo.png")
        self.assertContains(response, "FPFund")
        self.assertNotContains(response, "/phase1/")
        css = Path("static/fund/css/app.css").read_text(encoding="utf-8")
        self.assertIn("#7D77F5", css)
        self.assertIn("background: #ffffff", css)

        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        member_response = self.client.get(reverse("dashboard"))
        for hidden in ["Acceptance Center", "Integrity Center", "Remediation Center", "Operations", "Bank & Reconciliation"]:
            self.assertNotContains(member_response, hidden)

    def test_member_account_routes_mark_my_account_active(self):
        account = get_member_account_summary(self.member.profile, self.fund)["account"]
        self.client.login(email=self.member.email, password="Founders!2026")
        detail_response = self.client.get(reverse("member_account_detail", args=[account.pk]))
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, 'href="/member-accounts/me/" class="nav-link active"')
        self.assertContains(detail_response, 'data-active-prefixes="/member-accounts/ /my/account/"')
        css = Path("static/fund/css/app.css").read_text(encoding="utf-8")
        self.assertIn("background: #ffffff", css)

        dashboard_response = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard_response, 'href="/dashboard/" class="nav-link active"')

    def test_dashboard_metric_cards_are_clickable_and_member_safe(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, 'class="card fpf-metric-card"')
        self.assertContains(response, 'href="/contributions/"')
        self.assertContains(response, "Posted Contributions")
        self.assertContains(response, 'href="/member-accounts/"')
        self.assertContains(response, "Active Members")

        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        member_response = self.client.get(reverse("dashboard"))
        self.assertNotContains(member_response, "Active Members")
        self.assertNotContains(member_response, 'href="/member-accounts/"')

    def test_floating_home_button_on_internal_pages_only(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("ledger_list"))
        self.assertContains(response, "fpf-floating-home")
        self.assertContains(response, 'href="/dashboard/"')
        login_response = self.client.get(reverse("login"))
        self.assertNotContains(login_response, "fpf-floating-home")

    def test_nav_chart_uses_closed_monthly_valuation_data_and_empty_state(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Closed NAV")
        self.assertContains(response, "12345.67")
        self.assertContains(response, "1.234567")
        self.assertNotContains(response, "Illustrative NAV")
        self.assertNotContains(response, "Placeholder")

        MonthlyValuation.objects.all().delete()
        empty_response = self.client.get(reverse("dashboard"))
        self.assertContains(empty_response, "No closed monthly valuations available yet.")

    def test_global_search_requires_login_and_respects_permissions(self):
        response = self.client.get(reverse("global_search"), {"q": "founder.member1"})
        self.assertEqual(response.status_code, 302)

        self.client.login(email=self.admin.email, password="Founders!2026")
        staff_response = self.client.get(reverse("global_search"), {"q": "founder.member1"})
        self.assertEqual(staff_response.status_code, 200)
        self.assertContains(staff_response, "founder.member1@firstprincipalfund.local")
        self.assertContains(staff_response, "Members")

        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        member_response = self.client.get(reverse("global_search"), {"q": "founder.admin"})
        self.assertEqual(member_response.status_code, 200)
        self.assertNotContains(member_response, "founder.admin@firstprincipalfund.local")
        self.assertContains(member_response, "No permitted results found")
        empty_response = self.client.get(reverse("global_search"))
        self.assertContains(empty_response, "Enter a reference")

    def test_settings_theme_persists_and_member_has_no_admin_section(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("user_settings"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Application Settings")
        post_response = self.client.post(reverse("user_settings"), {"theme": "dark", "compact_density": "on"})
        self.assertEqual(post_response.status_code, 302)
        preference = UserPreference.objects.get(user=self.admin)
        self.assertEqual(preference.theme, UserPreference.Theme.DARK)
        themed_response = self.client.get(reverse("dashboard"))
        self.assertContains(themed_response, 'data-theme="dark"')
        ledger_response = self.client.get(reverse("ledger_list"))
        self.assertContains(ledger_response, 'data-theme="dark"')
        account = get_member_account_summary(self.member.profile, self.fund)["account"]
        account_response = self.client.get(reverse("member_account_detail", args=[account.pk]))
        self.assertContains(account_response, 'data-theme="dark"')
        css = Path("static/fund/css/app.css").read_text(encoding="utf-8")
        self.assertIn('body[data-theme="dark"]', css)
        self.assertIn(".list-group-item", css)
        self.assertIn(".main-wrapper", css)

        light_response = self.client.post(reverse("user_settings"), {"theme": "light"})
        self.assertEqual(light_response.status_code, 302)
        self.assertEqual(UserPreference.objects.get(user=self.admin).theme, UserPreference.Theme.LIGHT)
        self.assertContains(self.client.get(reverse("dashboard")), 'data-theme="light"')

        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        member_response = self.client.get(reverse("user_settings"))
        self.assertEqual(member_response.status_code, 200)
        self.assertNotContains(member_response, "Application Settings")

    def test_auditor_read_only_action_visibility_and_regression_routes(self):
        self.client.login(email=self.auditor.email, password="Founders!2026")
        response = self.client.get(reverse("acceptance_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Create")
        self.client.logout()

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("ledger_list")).status_code, 200)
        self.assertEqual(self.client.get("/phase1/").status_code, 410)

    def test_milestone25a_commands_and_route_matrix(self):
        call_command("seed_milestone25a_demo", verbosity=0)
        call_command("ui_polish_status", stdout=StringIO())
        call_command("route_permission_check", stdout=StringIO())
        run = RoutePermissionCheckRun.objects.latest("created_at")
        paths = [row["path"] for row in run.results]
        self.assertIn("/search/", paths)
        self.assertIn("/modules/settings/", paths)
        self.assertIn("/operations/runbooks/", paths)
        self.assertIn("/phase1/", paths)
