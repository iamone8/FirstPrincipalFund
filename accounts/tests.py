from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import Currency


class RoleAndLoginTests(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)

    def test_seed_creates_required_roles(self):
        expected_roles = {
            "Founder Admin",
            "Founder Member",
            "Treasurer",
            "Secretary",
            "Auditor",
            "Loans Officer",
            "Investment Officer",
            "Read-Only Member",
        }
        self.assertEqual(set(Role.objects.values_list("name", flat=True)), expected_roles)
        self.assertTrue(Role.objects.get(name="Founder Admin").is_privileged)
        self.assertTrue(Role.objects.get(name="Loans Officer").is_future_ready)

    def test_seed_creates_three_founder_profiles(self):
        self.assertEqual(MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).count(), 3)
        self.assertEqual(Currency.objects.get(code="GBP").is_base_currency, True)
        self.assertTrue(Currency.objects.filter(code="USD", is_active=True).exists())

    def test_login_page_and_email_login_work(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "First Principal Fund")

        logged_in = self.client.login(
            email="founder.admin@firstprincipalfund.local",
            password="Founders!2026",
        )
        self.assertTrue(logged_in)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "First Principal Fund Dashboard")

    def test_custom_user_uses_email_as_username_field(self):
        User = get_user_model()
        self.assertEqual(User.USERNAME_FIELD, "email")
