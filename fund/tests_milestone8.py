import hashlib
import shutil
import tempfile
from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import MemberProfile, Role
from fund.models import (
    AuditLog,
    DocumentAcknowledgement,
    GovernanceDecision,
    GovernanceDocument,
    MeetingRecord,
    ScenarioTest,
)
from fund.services import (
    acknowledge_document,
    approve_governance_decision,
    approve_governance_document,
    approve_meeting_record,
    create_governance_decision,
    create_meeting_record,
    create_scenario_test,
    generate_acknowledgements_for_document,
    implement_governance_decision,
    mark_overdue_acknowledgements,
    resolve_scenario_test,
    seed_scenario_templates,
    upload_governance_document,
    waive_acknowledgement,
)


class Milestone8GovernanceTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_root)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.media_root, ignore_errors=True))

        call_command("seed_demo", verbosity=0)
        self.User = get_user_model()
        self.admin = self.User.objects.get(email="founder.admin@firstprincipalfund.local")
        self.member1 = MemberProfile.objects.get(membership_number="FPF-002")
        self.member2 = MemberProfile.objects.get(membership_number="FPF-003")
        self.treasurer = self._create_profile_user("treasurer.m8@firstprincipalfund.local", "Treasurer", "FPF-M8-T")
        self.secretary = self._create_profile_user("secretary.m8@firstprincipalfund.local", "Secretary", "FPF-M8-S")
        self.auditor = self._create_profile_user("auditor.m8@firstprincipalfund.local", "Auditor", "FPF-M8-A")

    def _create_profile_user(self, email, role_name, membership_number):
        role = Role.objects.get(name=role_name)
        user = self.User.objects.create_user(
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
            date_joined_fund=date.today(),
        )
        return user

    def _file(self, name="governance.txt", body="Governance evidence"):
        return ContentFile(body.encode("utf-8"), name=name)

    def _document(self, document_type=GovernanceDocument.DocumentType.CONSTITUTION, version="1.0", title="Test Constitution", visibility=GovernanceDocument.Visibility.ALL_MEMBERS, requires_ack=False):
        return upload_governance_document(
            title=title,
            document_type=document_type,
            version=version,
            file=self._file(f"{title.lower().replace(' ', '-')}-{version}.txt", f"{title} {version}"),
            uploaded_by=self.admin,
            summary="Test governance document.",
            visibility=visibility,
            requires_acknowledgement=requires_ack,
            acknowledgement_due_days=7 if requires_ack else None,
        )

    def test_governance_document_creation_stores_file_hash(self):
        document = self._document()
        expected_hash = hashlib.sha256(b"Test Constitution 1.0").hexdigest()

        self.assertEqual(document.file_hash, expected_hash)
        self.assertEqual(document.status, GovernanceDocument.Status.DRAFT)

    def test_approving_document_marks_it_current(self):
        document = approve_governance_document(self._document(), self.admin, reason="Approve current constitution")

        self.assertEqual(document.status, GovernanceDocument.Status.CURRENT)
        self.assertTrue(document.is_current)
        self.assertEqual(document.approved_by, self.admin)
        self.assertIsNotNone(document.approved_date)

    def test_approving_new_current_document_supersedes_previous_current(self):
        old_document = approve_governance_document(self._document(version="1.0"), self.admin)
        new_document = self._document(version="2.0", title="Test Constitution Updated")

        approved_new = approve_governance_document(new_document, self.admin, reason="Replace constitution")
        old_document.refresh_from_db()

        self.assertEqual(old_document.status, GovernanceDocument.Status.SUPERSEDED)
        self.assertFalse(old_document.is_current)
        self.assertEqual(approved_new.supersedes, old_document)

    def test_current_document_cannot_be_silently_overwritten(self):
        document = approve_governance_document(self._document(), self.admin)
        document = GovernanceDocument.objects.get(pk=document.pk)
        document.summary = "Silent edit"

        with self.assertRaises(ValidationError):
            document.save()

    def test_acknowledgement_records_generated_for_active_members(self):
        document = approve_governance_document(
            self._document(document_type=GovernanceDocument.DocumentType.MEMBER_AGREEMENT, title="Member Agreement", requires_ack=True),
            self.admin,
        )

        acknowledgements = generate_acknowledgements_for_document(document, self.secretary)

        self.assertEqual(len(acknowledgements), MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE).count())
        self.assertTrue(DocumentAcknowledgement.objects.filter(document=document, member=self.member1).exists())

    def test_member_can_acknowledge_own_document(self):
        document = approve_governance_document(
            self._document(document_type=GovernanceDocument.DocumentType.MEMBER_AGREEMENT, title="Member Agreement", requires_ack=True),
            self.admin,
        )
        acknowledgement = DocumentAcknowledgement.objects.get(document=document, member=self.member1)

        acknowledged = acknowledge_document(acknowledgement, self.member1.user, acknowledgement_text="I agree to the member agreement.")

        self.assertEqual(acknowledged.status, DocumentAcknowledgement.Status.ACKNOWLEDGED)
        self.assertIsNotNone(acknowledged.acknowledged_at)
        self.assertEqual(acknowledged.acknowledgement_text, "I agree to the member agreement.")

    def test_member_cannot_acknowledge_for_another_member(self):
        document = approve_governance_document(
            self._document(document_type=GovernanceDocument.DocumentType.MEMBER_AGREEMENT, title="Member Agreement", requires_ack=True),
            self.admin,
        )
        other_acknowledgement = DocumentAcknowledgement.objects.get(document=document, member=self.member2)

        with self.assertRaises(PermissionDenied):
            acknowledge_document(other_acknowledgement, self.member1.user, acknowledgement_text="Not mine")

    def test_overdue_acknowledgement_command_marks_pending_records(self):
        document = approve_governance_document(
            self._document(document_type=GovernanceDocument.DocumentType.MEMBER_AGREEMENT, title="Member Agreement", requires_ack=True),
            self.admin,
        )
        DocumentAcknowledgement.objects.filter(document=document).update(due_date=date(2026, 1, 1))

        marked = mark_overdue_acknowledgements(date(2026, 1, 2))

        self.assertGreater(len(marked), 0)
        self.assertEqual(DocumentAcknowledgement.objects.filter(document=document, status=DocumentAcknowledgement.Status.OVERDUE).count(), DocumentAcknowledgement.objects.filter(document=document).count())

    def test_founder_admin_can_waive_acknowledgement_with_reason(self):
        document = approve_governance_document(
            self._document(document_type=GovernanceDocument.DocumentType.MEMBER_AGREEMENT, title="Member Agreement", requires_ack=True),
            self.admin,
        )
        acknowledgement = DocumentAcknowledgement.objects.get(document=document, member=self.member1)

        with self.assertRaises(ValidationError):
            waive_acknowledgement(acknowledgement, self.admin, "")
        waived = waive_acknowledgement(acknowledgement, self.admin, "Member has left the fund.")

        self.assertEqual(waived.status, DocumentAcknowledgement.Status.WAIVED)
        self.assertEqual(waived.waiver_reason, "Member has left the fund.")

    def test_non_admin_cannot_waive_acknowledgement(self):
        document = approve_governance_document(
            self._document(document_type=GovernanceDocument.DocumentType.MEMBER_AGREEMENT, title="Member Agreement", requires_ack=True),
            self.admin,
        )
        acknowledgement = DocumentAcknowledgement.objects.get(document=document, member=self.member1)

        with self.assertRaises(PermissionDenied):
            waive_acknowledgement(acknowledgement, self.treasurer, "No")

    def test_governance_decision_can_be_created_approved_and_implemented(self):
        decision = create_governance_decision(
            title="Approve test decision",
            decision_type=GovernanceDecision.DecisionType.GENERAL_RESOLUTION,
            description="Test decision",
            proposed_by=self.secretary,
        )
        approved = approve_governance_decision(decision, self.admin, reason="Approved")
        implemented = implement_governance_decision(approved, self.admin, notes="Implemented")

        self.assertEqual(implemented.status, GovernanceDecision.Status.IMPLEMENTED)
        self.assertEqual(implemented.implementation_notes, "Implemented")

    def test_approved_decision_cannot_be_silently_edited(self):
        decision = approve_governance_decision(
            create_governance_decision(
                title="Immutable decision",
                decision_type=GovernanceDecision.DecisionType.GENERAL_RESOLUTION,
                description="Test decision",
                proposed_by=self.secretary,
            ),
            self.admin,
        )
        decision = GovernanceDecision.objects.get(pk=decision.pk)
        decision.title = "Changed"

        with self.assertRaises(ValidationError):
            decision.save()

    def test_meeting_record_can_link_decisions_and_documents(self):
        document = approve_governance_document(self._document(), self.admin)
        decision = approve_governance_decision(
            create_governance_decision(
                title="Meeting-linked decision",
                decision_type=GovernanceDecision.DecisionType.POLICY_APPROVAL,
                description="Decision linked to meeting",
                proposed_by=self.secretary,
                linked_document=document,
            ),
            self.admin,
        )

        meeting = create_meeting_record(
            title="Governance meeting",
            meeting_type=MeetingRecord.MeetingType.FOUNDERS_MEETING,
            meeting_date=date(2026, 6, 15),
            recorded_by=self.secretary,
            attendees=[self.member1, self.member2],
            linked_documents=[document],
            linked_decisions=[decision],
        )
        approved_meeting = approve_meeting_record(meeting, self.admin)

        self.assertEqual(approved_meeting.status, MeetingRecord.Status.APPROVED)
        self.assertIn(document, approved_meeting.linked_documents.all())
        self.assertIn(decision, approved_meeting.linked_decisions.all())

    def test_scenario_templates_seed_idempotently_and_high_risk_gap_is_visible(self):
        first = seed_scenario_templates(self.admin)
        second = seed_scenario_templates(self.admin)
        high_gap = create_scenario_test(
            title="High risk gap",
            scenario_type=ScenarioTest.ScenarioType.MEMBER_DEATH_OR_INCAPACITY,
            description="High risk scenario",
            gaps_found="Constitution needs more detail.",
            risk_rating=ScenarioTest.RiskRating.HIGH,
            created_by=self.secretary,
        )

        self.assertGreater(len(first["created"]), 0)
        self.assertEqual(len(second["created"]), 0)
        self.assertTrue(ScenarioTest.objects.filter(pk=high_gap.pk, risk_rating=ScenarioTest.RiskRating.HIGH, status=ScenarioTest.Status.OPEN).exists())

    def test_scenario_can_be_resolved(self):
        scenario = create_scenario_test(
            title="Resolve me",
            scenario_type=ScenarioTest.ScenarioType.DISPUTE,
            description="A dispute scenario",
            risk_rating=ScenarioTest.RiskRating.HIGH,
            created_by=self.secretary,
        )

        resolved = resolve_scenario_test(scenario, self.admin, decision="Founder Admin resolution", notes="Resolved in test")

        self.assertEqual(resolved.status, ScenarioTest.Status.RESOLVED)
        self.assertIsNotNone(resolved.resolved_at)

    def test_member_can_view_member_visible_documents_only(self):
        member_doc = approve_governance_document(
            self._document(document_type=GovernanceDocument.DocumentType.CODE_OF_CONDUCT, title="Code Of Conduct", visibility=GovernanceDocument.Visibility.ALL_MEMBERS),
            self.admin,
        )
        admin_doc = approve_governance_document(
            self._document(document_type=GovernanceDocument.DocumentType.RISK_POLICY, title="Admin Risk Policy", visibility=GovernanceDocument.Visibility.ADMINS_ONLY),
            self.admin,
        )

        self.client.login(email=self.member1.user.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("governance_document_detail", args=[member_doc.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("governance_document_detail", args=[admin_doc.pk])).status_code, 403)

    def test_auditor_is_read_only(self):
        document = self._document()

        self.client.login(email=self.auditor.email, password="Founders!2026")
        self.assertEqual(self.client.get(reverse("governance_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("governance_document_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("governance_document_upload")).status_code, 403)
        self.assertEqual(self.client.get(reverse("governance_document_approve", args=[document.pk])).status_code, 403)

    def test_secretary_can_upload_draft_but_not_approve_final_policy(self):
        document = upload_governance_document(
            title="Secretary Draft",
            document_type=GovernanceDocument.DocumentType.PRIVACY_POLICY,
            version="1.0",
            file=self._file("secretary-draft.txt", "Secretary draft"),
            uploaded_by=self.secretary,
            visibility=GovernanceDocument.Visibility.ALL_MEMBERS,
        )

        self.assertEqual(document.status, GovernanceDocument.Status.DRAFT)
        with self.assertRaises(PermissionDenied):
            approve_governance_document(document, self.secretary)

    def test_audit_logs_are_created_for_governance_lifecycle(self):
        document = approve_governance_document(self._document(), self.admin, reason="Audit approval")
        decision = approve_governance_decision(
            create_governance_decision(
                title="Audit decision",
                decision_type=GovernanceDecision.DecisionType.GENERAL_RESOLUTION,
                description="Audit decision",
                proposed_by=self.secretary,
            ),
            self.admin,
        )
        scenario = create_scenario_test(
            title="Audit scenario",
            scenario_type=ScenarioTest.ScenarioType.DISPUTE,
            description="Audit scenario",
            risk_rating=ScenarioTest.RiskRating.HIGH,
            created_by=self.secretary,
        )
        resolve_scenario_test(scenario, self.admin, decision=decision, notes="Audit resolve")

        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("document uploaded", actions)
        self.assertIn("document approved", actions)
        self.assertIn("governance decision created", actions)
        self.assertIn("governance decision approved", actions)
        self.assertIn("scenario test created", actions)
        self.assertIn("scenario test resolved", actions)

    def test_seed_milestone8_demo_command_is_idempotent(self):
        call_command("seed_milestone8_demo", verbosity=0)
        first_counts = (
            GovernanceDocument.objects.count(),
            GovernanceDecision.objects.count(),
            MeetingRecord.objects.count(),
            ScenarioTest.objects.count(),
        )
        call_command("seed_milestone8_demo", verbosity=0)

        self.assertEqual(
            first_counts,
            (
                GovernanceDocument.objects.count(),
                GovernanceDecision.objects.count(),
                MeetingRecord.objects.count(),
                ScenarioTest.objects.count(),
            ),
        )
