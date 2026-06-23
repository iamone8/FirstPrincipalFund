from datetime import date
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import (
    AssetPerformanceRecord,
    AuditLog,
    Fund,
    InvestmentAsset,
    InvestmentHolding,
    LedgerTransaction,
    MemberMonthlyStatement,
    MemberPerformanceSummary,
    MonthlyValuation,
    PerformanceDataWarning,
    PerformanceReportDecision,
    PortfolioPerformancePeriod,
)
from fund.services import (
    calculate_portfolio_performance,
    create_performance_period,
    get_unit_price_return,
    publish_performance_period,
    review_performance_period,
)


class Milestone16PerformanceReportingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_milestone15_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.member2 = cls.User.objects.get(email="founder.member2@firstprincipalfund.local")
        cls.treasurer = cls._create_profile_user("treasurer.m16@firstprincipalfund.local", "Treasurer", "FPF-M16-T")
        cls.auditor = cls._create_profile_user("auditor.m16@firstprincipalfund.local", "Auditor", "FPF-M16-A")
        cls.applicant = cls.User.objects.create_user(
            email="applicant.m16@firstprincipalfund.local",
            username="applicant.m16",
            password="Founders!2026",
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
            date_joined_fund=date.today(),
        )
        return user

    def _dates(self):
        closed = list(MonthlyValuation.objects.filter(fund=self.fund, close_status=MonthlyValuation.CloseStatus.CLOSED).order_by("period_end"))
        self.assertTrue(closed)
        if len(closed) == 1:
            return closed[0].period_end, closed[0].period_end
        return closed[-2].period_end, closed[-1].period_end

    def _period(self, label="M16 test period"):
        start_date, end_date = self._dates()
        return create_performance_period(
            self.fund,
            self.admin,
            PortfolioPerformancePeriod.PeriodType.MONTHLY,
            start_date,
            end_date,
            notes=label,
        )

    def _published_period(self, label="M16 published period"):
        period = calculate_portfolio_performance(self._period(label), self.admin)
        period = review_performance_period(period, self.admin, notes="Reviewed in test.")
        return publish_performance_period(
            period,
            self.admin,
            reason="Test publication with accepted data-quality warnings where present.",
            accept_critical_warnings=True,
        )

    def test_performance_period_can_be_created_and_decision_is_immutable(self):
        period = self._period("M16 creation test")

        self.assertEqual(period.status, PortfolioPerformancePeriod.Status.DRAFT)
        decision = period.decisions.get(decision_type=PerformanceReportDecision.DecisionType.CREATED)
        decision.notes = "Changed"
        with self.assertRaises(ValidationError):
            decision.save()
        self.assertTrue(AuditLog.objects.filter(action="performance period created", object_id=str(period.pk)).exists())

    def test_calculation_creates_records_and_does_not_mutate_source_records(self):
        period = self._period("M16 calculation test")
        before = {
            "ledger": LedgerTransaction.objects.count(),
            "holdings": InvestmentHolding.objects.count(),
            "valuations": MonthlyValuation.objects.count(),
            "statements": MemberMonthlyStatement.objects.count(),
        }

        calculated = calculate_portfolio_performance(period, self.admin)

        self.assertEqual(calculated.status, PortfolioPerformancePeriod.Status.CALCULATED)
        self.assertTrue(calculated.decisions.filter(decision_type=PerformanceReportDecision.DecisionType.CALCULATED).exists())
        self.assertGreater(MemberPerformanceSummary.objects.filter(performance_period=calculated).count(), 0)
        if InvestmentAsset.objects.filter(fund=self.fund).exists():
            self.assertGreater(AssetPerformanceRecord.objects.filter(performance_period=calculated).count(), 0)
        self.assertEqual(LedgerTransaction.objects.count(), before["ledger"])
        self.assertEqual(InvestmentHolding.objects.count(), before["holdings"])
        self.assertEqual(MonthlyValuation.objects.count(), before["valuations"])
        self.assertEqual(MemberMonthlyStatement.objects.count(), before["statements"])

    def test_unit_price_return_uses_closed_monthly_valuations(self):
        start_date, end_date = self._dates()
        start_price, end_price, unit_return = get_unit_price_return(self.fund, start_date, end_date)

        self.assertIsInstance(start_price, Decimal)
        self.assertIsInstance(end_price, Decimal)
        self.assertIsInstance(unit_return, Decimal)

    def test_missing_monthly_valuation_blocks_publish_until_admin_accepts_warning(self):
        period = create_performance_period(
            self.fund,
            self.admin,
            PortfolioPerformancePeriod.PeriodType.CUSTOM,
            date(1900, 1, 1),
            date(1900, 1, 31),
            notes="M16 missing valuation test",
        )
        period = calculate_portfolio_performance(period, self.admin)
        self.assertTrue(period.warnings.filter(warning_type=PerformanceDataWarning.WarningType.MISSING_CLOSING_MONTHLY_VALUATION).exists())
        period = review_performance_period(period, self.admin, notes="Reviewed despite missing data.")

        with self.assertRaises(ValidationError):
            publish_performance_period(period, self.admin)

        published = publish_performance_period(period, self.admin, reason="Explicit test acceptance.", accept_critical_warnings=True)
        self.assertEqual(published.status, PortfolioPerformancePeriod.Status.PUBLISHED)
        with self.assertRaises(ValidationError):
            calculate_portfolio_performance(published, self.admin)

    def test_archive_requires_reason(self):
        period = self._published_period("M16 archive test")

        from fund.services import archive_performance_period

        with self.assertRaises(ValidationError):
            archive_performance_period(period, self.admin, "")
        archived = archive_performance_period(period, self.admin, "Superseded by test report.")
        self.assertEqual(archived.status, PortfolioPerformancePeriod.Status.ARCHIVED)

    def test_treasurer_can_calculate_but_cannot_publish_and_auditor_is_read_only(self):
        period = self._period("M16 permission test")
        calculated = calculate_portfolio_performance(period, self.treasurer)
        self.assertEqual(calculated.status, PortfolioPerformancePeriod.Status.CALCULATED)
        reviewed = review_performance_period(calculated, self.treasurer, notes="Treasurer review.")

        with self.assertRaises(PermissionDenied):
            publish_performance_period(reviewed, self.treasurer, reason="Treasurer should not publish.")

        self.client.force_login(self.auditor)
        response = self.client.get(reverse("performance_period_list"))
        self.assertEqual(response.status_code, 200)
        response = self.client.post(reverse("performance_period_calculate", args=[reviewed.pk]), {})
        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.member)
        response = self.client.get(reverse("performance_period_list"))
        self.assertEqual(response.status_code, 403)

    def test_member_can_view_only_own_published_summary(self):
        period = self._published_period("M16 member visibility test")
        profile = self.member.profile
        other_profile = self.member2.profile
        own_summary = MemberPerformanceSummary.objects.get(performance_period=period, member=profile)
        other_summary = MemberPerformanceSummary.objects.get(performance_period=period, member=other_profile)

        self.client.force_login(self.member)
        response = self.client.get(reverse("my_performance"))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse("my_performance_detail", args=[own_summary.pk]))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse("my_performance_detail", args=[other_summary.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(AuditLog.objects.filter(action="member performance summary viewed", object_id=str(own_summary.pk)).exists())

    def test_applicant_has_no_performance_access(self):
        self.client.force_login(self.applicant)

        response = self.client.get(reverse("performance_dashboard"), follow=True)

        self.assertEqual(response.status_code, 403)

    def test_performance_routes_reports_and_commands(self):
        period = calculate_portfolio_performance(self._period("M16 route test"), self.admin)
        self.client.force_login(self.admin)

        routes = [
            reverse("performance_dashboard"),
            reverse("performance_period_list"),
            reverse("performance_period_detail", args=[period.pk]),
            reverse("performance_asset_list", args=[period.pk]),
            reverse("performance_member_list", args=[period.pk]),
            reverse("performance_reports"),
        ]
        for route in routes:
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200, route)

        response = self.client.get(reverse("performance_reports") + f"?report=portfolio&period={period.pk}&format=csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertTrue(AuditLog.objects.filter(action="performance report exported").exists())

        seed_out = StringIO()
        call_command("seed_milestone16_demo", stdout=seed_out, verbosity=0)
        call_command("seed_milestone16_demo", stdout=StringIO(), verbosity=0)
        self.assertIn("Milestone 16", seed_out.getvalue())

        command_out = StringIO()
        start_date, end_date = self._dates()
        call_command(
            "calculate_portfolio_performance",
            "--fund",
            "First Principal Fund",
            "--start",
            str(start_date),
            "--end",
            str(end_date),
            "--period-type",
            "monthly",
            stdout=command_out,
        )
        self.assertIn("return=", command_out.getvalue())

        reconcile_out = StringIO()
        call_command("reconcile_performance_reports", stdout=reconcile_out)
        self.assertIn("Performance report reconciliation", reconcile_out.getvalue())
