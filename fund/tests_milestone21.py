import shutil
import tempfile
import zipfile
from datetime import date
from decimal import Decimal
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    BackupRecord,
    Currency,
    ExportPack,
    ExportPackDecision,
    ExportPackItem,
    Fund,
    LedgerTransaction,
    MemberAccount,
    MemberAnnualSummary,
    MemberMonthlySnapshot,
    MonthlyValuation,
    ReportingPeriod,
)
from fund.reporting import (
    create_all_member_annual_summaries,
    create_export_pack,
    create_reporting_period,
    finalise_reporting_period,
    generate_export_pack,
    get_export_policy,
    prepare_reporting_period,
    protected_export_pack_download,
    publish_member_annual_summary,
    reconcile_export_packs,
    review_reporting_period,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone21ReportingExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.currency = Currency.objects.get(code="GBP")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member_user = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.member2_user = cls.User.objects.get(email="founder.member2@firstprincipalfund.local")
        cls.treasurer = cls._create_profile_user("treasurer.m21@firstprincipalfund.local", "Treasurer", "FPF-M21-T")
        cls.auditor = cls._create_profile_user("auditor.m21@firstprincipalfund.local", "Auditor", "FPF-M21-A")

        cls.valuation = MonthlyValuation.objects.create(
            fund=cls.fund,
            year=2097,
            month=12,
            period_start=date(2097, 12, 1),
            period_end=date(2097, 12, 31),
            opening_nav=Decimal("500.00"),
            closing_nav=Decimal("650.00"),
            opening_units=Decimal("500.000000"),
            closing_units=Decimal("650.000000"),
            opening_unit_price=Decimal("1.000000"),
            closing_unit_price=Decimal("1.000000"),
            close_status=MonthlyValuation.CloseStatus.CLOSED,
            prepared_by=cls.admin,
            approved_by=cls.admin,
            closed_at=timezone.now(),
        )
        cls._ensure_account_and_snapshot(cls.member_user.profile, Decimal("100.000000"), Decimal("100.00"))
        cls._ensure_account_and_snapshot(cls.member2_user.profile, Decimal("200.000000"), Decimal("200.00"))
        LedgerTransaction.objects.create(
            transaction_reference="FPF-M21-CONTRIB-1",
            transaction_type=LedgerTransaction.TransactionType.CONTRIBUTION,
            fund=cls.fund,
            member=cls.member_user.profile,
            transaction_date=date(2097, 12, 15),
            posted_date=date(2097, 12, 15),
            description="Milestone 21 posted contribution",
            original_amount=Decimal("25.00"),
            original_currency=cls.currency,
            base_amount=Decimal("25.00"),
            base_currency=cls.currency,
            direction=LedgerTransaction.Direction.INFLOW,
            status=LedgerTransaction.Status.POSTED,
            created_by=cls.admin,
            approved_by=cls.admin,
            posted_at=timezone.now(),
        )
        BackupRecord.objects.create(
            backup_reference="FPF-BACKUP-M21-TEST",
            backup_type=BackupRecord.BackupType.DATABASE,
            status=BackupRecord.Status.VERIFIED,
            storage_location="test",
            filename="backup.sql",
            created_by=cls.admin,
            completed_at=timezone.now(),
            verified_by=cls.admin,
            verified_at=timezone.now(),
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

    @classmethod
    def _ensure_account_and_snapshot(cls, profile, units, value):
        MemberAccount.objects.update_or_create(
            member=profile,
            fund=cls.fund,
            defaults={
                "status": MemberAccount.Status.ACTIVE,
                "total_units": units,
                "current_value_base": value,
                "total_contributions_base": value,
            },
        )
        MemberMonthlySnapshot.objects.create(
            member=profile,
            fund=cls.fund,
            monthly_valuation=cls.valuation,
            year=cls.valuation.year,
            month=cls.valuation.month,
            opening_units=units,
            closing_units=units,
            opening_value=value,
            closing_value=value,
            unit_price=Decimal("1.000000"),
        )

    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.settings_override = override_settings(EXPORT_ROOT=self.tmpdir / "exports", BACKUP_ROOT=self.tmpdir / "backups")
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.tmpdir, ignore_errors=True))

    def _period(self, title="Milestone 21 Test Period"):
        return create_reporting_period(
            self.fund,
            self.admin,
            title=title,
            start_date=date(2097, 1, 1),
            end_date=date(2097, 12, 31),
            period_type=ReportingPeriod.PeriodType.ANNUAL,
            reporting_basis=ReportingPeriod.ReportingBasis.CASH,
            notes="M21 test period.",
        )

    def test_reporting_period_lifecycle_and_finalised_immutability(self):
        period = self._period("Milestone 21 Lifecycle")
        self.assertEqual(period.status, ReportingPeriod.Status.DRAFT)
        prepare_reporting_period(period, self.treasurer, notes="Treasurer prepared.")
        period.refresh_from_db()
        self.assertEqual(period.status, ReportingPeriod.Status.PREPARED)
        review_reporting_period(period, self.admin, notes="Founder reviewed.")
        period.refresh_from_db()
        finalise_reporting_period(period, self.admin, reason="Founder finalisation for test.")
        period.refresh_from_db()
        self.assertEqual(period.status, ReportingPeriod.Status.FINALISED)
        period.title = "Attempted rewrite"
        with self.assertRaises(ValidationError):
            period.save()
        self.assertTrue(ExportPackDecision.objects.filter(reporting_period=period, decision_type=ExportPackDecision.DecisionType.PERIOD_FINALISED).exists())

    def test_member_summary_generation_publish_and_member_scoping(self):
        period = self._period("Milestone 21 Summaries")
        summaries = create_all_member_annual_summaries(period, actor=self.treasurer)
        self.assertGreaterEqual(len(summaries), 2)
        summary = MemberAnnualSummary.objects.get(reporting_period=period, member=self.member_user.profile)
        self.assertEqual(summary.total_contributions, Decimal("25.00"))
        self.assertFalse(summary.member_visible)

        with self.assertRaises(PermissionDenied):
            create_all_member_annual_summaries(period, actor=self.auditor)

        publish_member_annual_summary(summary, self.admin, notes="Publish for member test.")
        summary.refresh_from_db()
        self.assertTrue(summary.member_visible)

        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get(reverse("my_annual_summary_detail", args=[summary.pk])).status_code, 200)

        self.client.force_login(self.member2_user)
        self.assertEqual(self.client.get(reverse("my_annual_summary_detail", args=[summary.pk])).status_code, 404)

    def test_export_pack_generation_manifest_download_and_permissions(self):
        period = self._period("Milestone 21 Packs")
        create_all_member_annual_summaries(period, actor=self.treasurer)
        pack = create_export_pack(period, self.admin, ExportPack.PackType.ACCOUNTANT_PACK, title="M21 Accountant Pack")
        generate_export_pack(pack, actor=self.admin)
        pack.refresh_from_db()

        self.assertEqual(pack.status, ExportPack.Status.COMPLETED)
        self.assertTrue(Path(pack.file).exists())
        self.assertTrue(pack.checksum_sha256)
        self.assertTrue(ExportPackItem.objects.filter(export_pack=pack, filename="manifest.json").exists())
        with zipfile.ZipFile(pack.file) as archive:
            names = set(archive.namelist())
            self.assertIn("README.txt", names)
            self.assertIn("manifest.json", names)
            self.assertIn("ledger_transactions.csv", names)
            self.assertIn("evidence_index.csv", names)
            readme = archive.read("README.txt").decode("utf-8")
            self.assertIn("not tax advice", readme.lower())

        with self.assertRaises(PermissionDenied):
            protected_export_pack_download(pack, self.member_user)
        self.assertTrue(protected_export_pack_download(pack, self.auditor).exists())
        self.assertTrue(AuditLog.objects.filter(action="export pack downloaded", object_id=str(pack.pk)).exists())

    def test_member_pack_is_member_scoped_and_protected(self):
        period = self._period("Milestone 21 Member Pack")
        create_all_member_annual_summaries(period, actor=self.treasurer)
        pack = create_export_pack(
            period,
            self.admin,
            ExportPack.PackType.MEMBER_PACK,
            title="M21 Member Pack",
            filters={"member_id": self.member_user.profile.pk},
        )
        generate_export_pack(pack, actor=self.admin)
        pack.refresh_from_db()
        with zipfile.ZipFile(pack.file) as archive:
            summary_csv = archive.read("member_annual_summary.csv").decode("utf-8")
            self.assertIn(self.member_user.email, summary_csv)
            self.assertNotIn(self.member2_user.email, summary_csv)

        self.assertTrue(protected_export_pack_download(pack, self.member_user).exists())
        with self.assertRaises(PermissionDenied):
            protected_export_pack_download(pack, self.member2_user)

    def test_auditor_is_read_only_and_routes_load(self):
        period = self._period("Milestone 21 Routes")
        self.client.force_login(self.admin)
        routes = [
            reverse("reporting_dashboard"),
            reverse("reporting_period_list"),
            reverse("reporting_period_detail", args=[period.pk]),
            reverse("reporting_checklist_detail", args=[period.pk]),
            reverse("member_annual_summary_list"),
            reverse("reporting_export_pack_list"),
            reverse("reporting_policy"),
        ]
        for route in routes:
            self.assertEqual(self.client.get(route).status_code, 200, route)

        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse("reporting_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("reporting_policy")).status_code, 403)
        with self.assertRaises(PermissionDenied):
            create_export_pack(period, self.auditor, ExportPack.PackType.AUDITOR_PACK)

    def test_commands_seed_generate_and_reconcile(self):
        out = StringIO()
        call_command("prepare_reporting_period", start_date="2097-01-01", end_date="2097-12-31", title="M21 Command Period", stdout=out)
        period = ReportingPeriod.objects.get(title="M21 Command Period")
        self.assertEqual(period.status, ReportingPeriod.Status.PREPARED)

        call_command("generate_member_annual_summaries", period_reference=period.period_reference, stdout=StringIO())
        self.assertTrue(period.member_annual_summaries.exists())

        out = StringIO()
        call_command("generate_export_pack", period_reference=period.period_reference, pack_type=ExportPack.PackType.ACCOUNTANT_PACK, title="M21 Command Pack", stdout=out)
        self.assertIn("Generated export pack", out.getvalue())

        results = reconcile_export_packs(reporting_period=period)
        self.assertTrue(results)
        self.assertTrue(all(result["ok"] for result in results))

        out = StringIO()
        call_command("reconcile_export_packs", period_reference=period.period_reference, stdout=out)
        self.assertIn("Checked", out.getvalue())
