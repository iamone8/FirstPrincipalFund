import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.acceptance import (
    seed_acceptance_packs,
    seed_clean_pilot_dataset,
    update_acceptance_case_status,
    upload_acceptance_evidence,
)
from fund.models import (
    AcceptanceTestCase,
    AcceptanceTestEvidence,
    AcceptanceTestPack,
    AuditLog,
    CleanPilotDatasetRun,
    Currency,
    Fund,
    LedgerTransaction,
    NotificationMessage,
    RoutePermissionCheckRun,
)
from fund.services import create_draft_transaction, post_transaction


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone24OperationalPolishTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        call_command("seed_notification_templates", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.currency = Currency.objects.get(code="GBP")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.auditor = cls._create_profile_user("auditor.m24@firstprincipalfund.local", "Auditor", "FPF-M24-A")
        cls.treasurer = cls._create_profile_user("treasurer.m24@firstprincipalfund.local", "Treasurer", "FPF-M24-T")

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

    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.settings_override = override_settings(MEDIA_ROOT=self.tmpdir / "media")
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.tmpdir, ignore_errors=True))

    def _seeded_case(self):
        seed_acceptance_packs(actor=self.admin, fund=self.fund)
        return AcceptanceTestCase.objects.filter(severity=AcceptanceTestCase.Severity.CRITICAL).first()

    def test_branding_templates_and_sidebar_css(self):
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "images/brand/fpf_logo.png")
        self.assertContains(response, "images/brand/favicon-512.png")
        self.assertNotContains(response, "/phase1/")
        css = Path("static/fund/css/app.css").read_text(encoding="utf-8")
        self.assertIn("#7D77F5", css)
        self.assertIn("background: #ffffff", css)

    def test_login_page_references_local_logo_and_favicon(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "images/brand/fpf_logo.png")
        self.assertContains(response, "images/brand/favicon-512.png")

    def test_ledger_list_handles_fund_level_transaction(self):
        draft = create_draft_transaction(
            fund=self.fund,
            transaction_type=LedgerTransaction.TransactionType.EXPENSE,
            transaction_date=timezone.localdate(),
            description="Fund-level test expense",
            original_amount="10.00",
            original_currency=self.currency,
            base_amount="10.00",
            base_currency=self.currency,
            direction=LedgerTransaction.Direction.OUTFLOW,
            created_by=self.admin,
            notes="Milestone 24 ledger regression.",
        )
        post_transaction(draft, approved_by=self.admin)
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("ledger_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, draft.transaction_reference)
        self.assertContains(response, "Fund")

    def test_phase1_route_is_gone_and_sidebar_replaced(self):
        self.assertEqual(self.client.get("/phase1/").status_code, 410)
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("dashboard"))
        self.assertNotContains(response, "Phase 1 Readiness")
        self.assertContains(response, "Acceptance Center")
        self.assertContains(response, "Operational Sign-Off")

    def test_acceptance_packs_seed_idempotently(self):
        first = seed_acceptance_packs(actor=self.admin, fund=self.fund)
        second = seed_acceptance_packs(actor=self.admin, fund=self.fund)
        self.assertGreater(first["case_created"], 0)
        self.assertEqual(second["case_created"], 0)
        self.assertGreaterEqual(AcceptanceTestPack.objects.count(), 5)

    def test_acceptance_case_status_and_notifications(self):
        case = self._seeded_case()
        update_acceptance_case_status(case, self.admin, AcceptanceTestCase.Status.FAILED, reason="Regression failure.")
        case.refresh_from_db()
        self.assertEqual(case.status, AcceptanceTestCase.Status.FAILED)
        self.assertTrue(AuditLog.objects.filter(action="acceptance case status updated").exists())
        self.assertTrue(NotificationMessage.objects.filter(event_type="critical_acceptance_case_failed").exists())

    def test_evidence_upload_download_permissions_and_no_ledger_mutation(self):
        case = self._seeded_case()
        before_ledger = LedgerTransaction.objects.count()
        evidence = upload_acceptance_evidence(
            case,
            self.admin,
            file=SimpleUploadedFile("acceptance.txt", b"route output"),
            evidence_type=AcceptanceTestEvidence.EvidenceType.COMMAND_OUTPUT,
            notes="Command output evidence.",
        )
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("acceptance_evidence_download", args=[evidence.pk])).status_code, 200)
        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("acceptance_evidence_download", args=[evidence.pk])).status_code, 403)

    def test_auditor_read_only_and_member_blocked(self):
        case = self._seeded_case()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("acceptance_dashboard")).status_code, 200)
        self.assertEqual(self.client.post(reverse("acceptance_case_pass", args=[case.pk]), {"notes": "audit attempt"}).status_code, 403)
        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("acceptance_dashboard")).status_code, 403)

    def test_clean_pilot_dataset_dry_run_and_seed(self):
        before_users = self.User.objects.count()
        dry_run = seed_clean_pilot_dataset(actor=self.admin, dry_run=True)
        self.assertEqual(dry_run.status, CleanPilotDatasetRun.Status.COMPLETED)
        self.assertEqual(self.User.objects.count(), before_users)
        seeded = seed_clean_pilot_dataset(actor=self.admin, member_count=2)
        self.assertEqual(seeded.status, CleanPilotDatasetRun.Status.COMPLETED)
        self.assertTrue(self.User.objects.filter(email="pilot.member1@firstprincipalfund.local").exists())

    def test_route_permission_check_command_runs_and_tracks_phase1(self):
        output = StringIO()
        call_command("route_permission_check", stdout=output)
        run = RoutePermissionCheckRun.objects.latest("created_at")
        self.assertIn("/ledger/", [row["path"] for row in run.results])
        phase1_rows = [row for row in run.results if row["path"] == "/phase1/"]
        self.assertTrue(phase1_rows)
        self.assertTrue(all(row["actual"] == 410 for row in phase1_rows))

    def test_acceptance_commands_and_reports(self):
        call_command("seed_acceptance_packs", verbosity=0)
        call_command("acceptance_status", stdout=StringIO())
        call_command("seed_milestone24_demo", verbosity=0)
        call_command("seed_milestone24_demo", verbosity=0)
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("acceptance_reports"), {"report_type": "packs", "download": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertTrue(AuditLog.objects.filter(action="acceptance report exported").exists())
