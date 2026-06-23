from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import MemberProfile
from fund.models import DocumentAcknowledgement, GovernanceDecision, GovernanceDocument, MeetingRecord, ScenarioTest
from fund.services import (
    approve_governance_decision,
    approve_governance_document,
    approve_meeting_record,
    create_governance_decision,
    create_meeting_record,
    create_scenario_test,
    generate_acknowledgements_for_document,
    seed_scenario_templates,
    upload_governance_document,
)


class Command(BaseCommand):
    help = "Seed Milestone 8 governance documents, acknowledgements, decisions, meetings, and scenarios."

    def _content_file(self, title, version, body):
        filename = f"{title.lower().replace(' ', '-')}-{version}.txt"
        return ContentFile(body.encode("utf-8"), name=filename)

    def _current_document(self, *, title, document_type, version, actor, visibility, summary, requires_acknowledgement=False, due_days=None):
        existing = GovernanceDocument.objects.filter(document_type=document_type, version=version).first()
        if existing is not None:
            if existing.requires_acknowledgement:
                generate_acknowledgements_for_document(existing, actor)
            return existing
        document = upload_governance_document(
            title=title,
            document_type=document_type,
            version=version,
            file=self._content_file(title, version, f"{title}\nVersion {version}\n\n{summary}\n"),
            uploaded_by=actor,
            summary=summary,
            effective_date=timezone.localdate(),
            visibility=visibility,
            requires_acknowledgement=requires_acknowledgement,
            acknowledgement_due_days=due_days,
            notes="Milestone 8 demo document.",
        )
        return approve_governance_document(document, actor, reason="Milestone 8 demo approval")

    def handle(self, *args, **options):
        call_command("seed_milestone7_demo", verbosity=0)
        User = get_user_model()
        actor = User.objects.get(email="founder.admin@firstprincipalfund.local")

        constitution = self._current_document(
            title="First Principal Fund Constitution",
            document_type=GovernanceDocument.DocumentType.CONSTITUTION,
            version="1.0",
            actor=actor,
            visibility=GovernanceDocument.Visibility.ALL_MEMBERS,
            summary="Current constitution for founder-led fund operations.",
        )
        withdrawal_policy = self._current_document(
            title="Withdrawal Request Policy",
            document_type=GovernanceDocument.DocumentType.WITHDRAWAL_POLICY,
            version="1.0",
            actor=actor,
            visibility=GovernanceDocument.Visibility.ALL_MEMBERS,
            summary="Governance policy for withdrawal request logging and approval.",
        )
        member_agreement = self._current_document(
            title="Founder Member Agreement",
            document_type=GovernanceDocument.DocumentType.MEMBER_AGREEMENT,
            version="1.0",
            actor=actor,
            visibility=GovernanceDocument.Visibility.ALL_MEMBERS,
            summary="Agreement requiring active members to acknowledge fund governance rules.",
            requires_acknowledgement=True,
            due_days=14,
        )
        generate_acknowledgements_for_document(member_agreement, actor)

        decision = GovernanceDecision.objects.filter(title="Approve current governance document pack").first()
        if decision is None:
            decision = create_governance_decision(
                title="Approve current governance document pack",
                decision_type=GovernanceDecision.DecisionType.POLICY_APPROVAL,
                description="Approve the constitution, withdrawal policy, and member agreement for Milestone 8 demo operations.",
                rationale="Governance evidence should support financial workflow decisions.",
                proposed_by=actor,
                voting_method=GovernanceDecision.VotingMethod.FOUNDER_ADMIN,
                linked_document=constitution,
            )
            approve_governance_decision(decision, actor, reason="Milestone 8 demo decision approval")

        meeting = MeetingRecord.objects.filter(title="Milestone 8 Governance Foundation Meeting").first()
        if meeting is None:
            attendees = MemberProfile.objects.filter(status=MemberProfile.Status.ACTIVE)
            meeting = create_meeting_record(
                title="Milestone 8 Governance Foundation Meeting",
                meeting_type=MeetingRecord.MeetingType.FOUNDERS_MEETING,
                meeting_date=timezone.localdate(),
                recorded_by=actor,
                chaired_by=actor,
                location_or_platform="First Principal Fund portal",
                attendees=attendees,
                agenda="Approve governance evidence workflow.",
                minutes="Founder Admin reviewed the governance foundation, document pack, decision trail, and acknowledgement workflow.",
                decisions_summary="Approved the governance document pack and scenario test foundation.",
                linked_documents=[constitution, withdrawal_policy, member_agreement],
                linked_decisions=[decision],
            )
            approve_meeting_record(meeting, actor)

        result = seed_scenario_templates(actor)
        high_gap = ScenarioTest.objects.filter(title="Milestone 8 high-risk governance gap").first()
        if high_gap is None:
            high_gap = create_scenario_test(
                title="Milestone 8 high-risk governance gap",
                scenario_type=ScenarioTest.ScenarioType.MEMBER_DEATH_OR_INCAPACITY,
                description="A founder member becomes unreachable before a withdrawal or estate instruction exists.",
                expected_rule_outcome="Constitution should define nominee, proof, voting, and payout evidence requirements.",
                gaps_found="Nominee evidence and emergency authority should be expanded before real disputes occur.",
                risk_rating=ScenarioTest.RiskRating.HIGH,
                constitution_update_required=True,
                policy_update_required=True,
                linked_document=constitution,
                linked_decision=decision,
                created_by=actor,
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded Milestone 8 demo data: "
                f"{GovernanceDocument.objects.count()} document(s), "
                f"{DocumentAcknowledgement.objects.count()} acknowledgement(s), "
                f"{GovernanceDecision.objects.count()} decision(s), "
                f"{MeetingRecord.objects.count()} meeting(s), "
                f"{len(result['created'])} new scenario template(s), high-risk gap #{high_gap.pk}."
            )
        )
