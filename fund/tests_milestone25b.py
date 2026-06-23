import shutil
import tempfile
import zipfile
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    Fund,
    GoNoGoDecision,
    LedgerTransaction,
    PilotSignoffItem,
    PilotSignoffPack,
    ProductionSimulationCheck,
    ProductionSimulationDecision,
    ProductionSimulationPolicy,
    ProductionSimulationRun,
    RoutePermissionCheckRun,
    SimulationEvidenceArchive,
)
from fund.production_simulation import (
    approve_go_decision,
    can_view_production_simulation,
    create_go_no_go_decision,
    create_production_simulation_run,
    generate_simulation_evidence_archive,
    get_production_simulation_policy,
    reject_go_decision,
    run_go_no_go_gate,
    seed_production_simulation_packs,
    signoff_pilot_pack,
    update_pilot_signoff_item,
)


@override_settings(SECURITY_DEVELOPMENT_2FA_BYPASS=True)
class Milestone25bProductionSimulationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.User = get_user_model()
        cls.fund = Fund.objects.select_related("base_currency").get(name="First Principal Fund")
        cls.admin = cls.User.objects.get(email="founder.admin@firstprincipalfund.local")
        cls.member = cls.User.objects.get(email="founder.member1@firstprincipalfund.local")
        cls.treasurer = cls._create_profile_user("treasurer.m25b@firstprincipalfund.local", "Treasurer", "FPF-M25B-T")
        cls.secretary = cls._create_profile_user("secretary.m25b@firstprincipalfund.local", "Secretary", "FPF-M25B-S")
        cls.auditor = cls._create_profile_user("auditor.m25b@firstprincipalfund.local", "Auditor", "FPF-M25B-A")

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

    def _run(self):
        return create_production_simulation_run(
            self.admin,
            {
                "fund": self.fund,
                "title": "Milestone 25b regression simulation",
                "simulation_type": ProductionSimulationRun.SimulationType.LOCAL_PILOT,
            },
        )

    def test_permissions_and_routes_are_staff_only(self):
        self.assertTrue(can_view_production_simulation(self.admin))
        self.assertTrue(can_view_production_simulation(self.auditor))
        self.assertFalse(can_view_production_simulation(self.member))

        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("production_simulation_dashboard")).status_code, 200)
        self.assertContains(self.client.get(reverse("dashboard")), "Production Simulation")
        self.client.logout()

        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("production_simulation_dashboard")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard")), "Production Simulation")
        self.client.logout()

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("production_simulation_dashboard")).status_code, 200)
        self.assertNotContains(self.client.get(reverse("production_simulation_dashboard")), "New Run")

    def test_seed_packs_and_auditor_read_only(self):
        run = self._run()
        result = seed_production_simulation_packs(actor=self.admin, fund=self.fund, run=run)
        self.assertGreaterEqual(result["created"], 5)
        self.assertEqual(seed_production_simulation_packs(actor=self.admin, fund=self.fund, run=run)["created"], 0)

        pack = PilotSignoffPack.objects.get(pack_type=PilotSignoffPack.PackType.AUDITOR)
        item = pack.items.first()
        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("pilot_signoff_pack_detail", args=[pack.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("pilot_signoff_item_pass", args=[item.pk]), {"notes": "audit attempt"}).status_code, 403)

    def test_signoff_blocks_failed_critical_item_until_waived_or_passed(self):
        seed_production_simulation_packs(actor=self.admin, fund=self.fund, run=self._run())
        pack = PilotSignoffPack.objects.get(pack_type=PilotSignoffPack.PackType.FOUNDER_ADMIN)
        item = pack.items.filter(severity=ProductionSimulationCheck.Severity.CRITICAL).first()
        update_pilot_signoff_item(item, self.admin, PilotSignoffItem.Status.FAILED, reason="Broken local check")
        with self.assertRaises(Exception):
            signoff_pilot_pack(pack, actor=self.admin)
        update_pilot_signoff_item(item, self.admin, PilotSignoffItem.Status.WAIVED, reason="Governance accepted for local pilot only")
        for pending in pack.items.exclude(pk=item.pk):
            update_pilot_signoff_item(pending, self.admin, PilotSignoffItem.Status.PASSED, notes="Checked")
        signed = signoff_pilot_pack(pack, actor=self.admin)
        self.assertEqual(signed.status, PilotSignoffPack.Status.SIGNED_OFF)
        self.assertTrue(ProductionSimulationDecision.objects.filter(decision_type=ProductionSimulationDecision.DecisionType.PACK_SIGNED_OFF).exists())

    def test_archive_generation_is_protected_and_excludes_sensitive_files(self):
        run = self._run()
        before_ledger = LedgerTransaction.objects.count()
        archive = generate_simulation_evidence_archive(run, actor=self.admin)
        self.assertEqual(LedgerTransaction.objects.count(), before_ledger)
        self.assertEqual(archive.status, SimulationEvidenceArchive.Status.COMPLETED)
        self.assertTrue(archive.file.name.startswith("protected/simulation_archives/"))
        with zipfile.ZipFile(archive.file.path) as zip_file:
            names = set(zip_file.namelist())
            self.assertIn("README.txt", names)
            self.assertIn("manifest.json", names)
            self.assertIn("simulation_checks.csv", names)
            manifest = zip_file.read("manifest.json").decode()
            self.assertIn('"sensitive_files_excluded_by_default": true', manifest)

        self.client.login(email=self.member.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("simulation_archive_download", args=[archive.pk])).status_code, 403)
        self.client.logout()
        self.client.login(email=self.admin.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("simulation_archive_download", args=[archive.pk])).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="production simulation archive downloaded").exists())

    def test_go_no_go_requires_reason_for_no_go_and_blocks_go_with_critical_failure(self):
        run = self._run()
        check = run.checks.filter(severity=ProductionSimulationCheck.Severity.CRITICAL).first()
        check.status = ProductionSimulationCheck.Status.FAILED
        check.actual_result = "Critical failure"
        check.save()
        decision = create_go_no_go_decision(run, self.admin, {"decision_title": "Local pilot decision"})
        with self.assertRaises(Exception):
            approve_go_decision(decision, actor=self.admin)
        with self.assertRaises(Exception):
            reject_go_decision(decision, actor=self.admin, reason="")
        rejected = reject_go_decision(decision, actor=self.admin, reason="Critical blockers remain.")
        self.assertEqual(rejected.status, GoNoGoDecision.Status.REJECTED_NO_GO)
        gate = run_go_no_go_gate(run)
        self.assertEqual(gate["recommendation"], "no_go")

        policy = get_production_simulation_policy(self.fund)
        policy.allow_governance_exception = True
        policy.save(update_fields=["allow_governance_exception"])
        decision2 = create_go_no_go_decision(run, self.admin, {"decision_title": "Exception path"})
        approved = approve_go_decision(decision2, actor=self.admin, reason="Governance exception for local pilot only.")
        self.assertEqual(approved.status, GoNoGoDecision.Status.APPROVED_GO)

    def test_search_and_route_matrix_cover_production_simulation(self):
        run = self._run()
        self.client.login(email=self.admin.email, password="Founders!2026")
        response = self.client.get(reverse("global_search"), {"q": run.run_reference})
        self.assertContains(response, "Production Simulation")
        self.client.logout()
        self.client.login(email=self.member.email, password="Founders!2026")
        member_response = self.client.get(reverse("global_search"), {"q": run.run_reference})
        self.assertContains(member_response, "No permitted results found")
        self.assertNotContains(member_response, "Production Simulation")

        call_command("route_permission_check", stdout=StringIO())
        route_run = RoutePermissionCheckRun.objects.latest("created_at")
        paths = [row["path"] for row in route_run.results]
        self.assertIn("/production-simulation/", paths)
        self.assertIn("/production-simulation/signoff-packs/", paths)
        member_rows = [row for row in route_run.results if row["path"] == "/production-simulation/" and row["role"] == "Founder Member"]
        self.assertTrue(member_rows)
        self.assertEqual(member_rows[0]["actual"], 403)

    def test_commands_seed_status_archive_and_go_no_go(self):
        call_command("seed_milestone25b_demo", verbosity=0)
        call_command("production_simulation_status", stdout=StringIO())
        call_command("generate_pilot_signoff_pack", stdout=StringIO())
        call_command("generate_simulation_archive", stdout=StringIO())
        call_command("go_no_go_check", stdout=StringIO())
        self.assertTrue(ProductionSimulationRun.objects.exists())
        self.assertTrue(PilotSignoffPack.objects.exists())
        self.assertTrue(SimulationEvidenceArchive.objects.exists())
