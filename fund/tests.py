from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from fund.models import Currency, Fund


class ProjectStartupTests(TestCase):
    def test_django_project_check_passes(self):
        call_command("check", verbosity=0)

    def test_db_status_reports_current_backend(self):
        output = StringIO()
        call_command("db_status", stdout=output)
        status = output.getvalue()

        self.assertIn("Database backend:", status)
        if connection.vendor == "sqlite":
            self.assertIn("Database backend: SQLite", status)
            self.assertIn("Database file:", status)
        elif connection.vendor == "postgresql":
            self.assertIn("Database backend: PostgreSQL", status)
            self.assertIn("Database name:", status)
            self.assertIn("Database host:", status)
            self.assertIn("Database port:", status)
            self.assertIn("Database user:", status)
        else:
            self.assertIn(connection.vendor, status)

    def test_dashboard_requires_authentication(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])


class FundModelTests(TestCase):
    def test_fund_and_currency_creation(self):
        gbp = Currency.objects.create(code="gbp", name="Pound Sterling", symbol="GBP", is_base_currency=True)
        fund = Fund.objects.create(base_currency=gbp)

        self.assertEqual(gbp.code, "GBP")
        self.assertEqual(fund.name, "First Principal Fund")
        self.assertEqual(fund.monthly_contribution_amount, Decimal("100.00"))

    def test_seed_demo_creates_default_fund(self):
        call_command("seed_demo", verbosity=0)

        fund = Fund.objects.get(name="First Principal Fund")
        self.assertEqual(fund.base_currency.code, "GBP")
        self.assertEqual(fund.monthly_contribution_amount, Decimal("100.00"))
        self.assertEqual(Role.objects.count(), 8)
