from django.core.management.base import BaseCommand

from fund.readiness_closure import get_readiness_closure_dashboard_summary


class Command(BaseCommand):
    help = "Print latest Milestone 29 readiness closure status."

    def handle(self, *args, **options):
        summary = get_readiness_closure_dashboard_summary()
        plan = summary["latest_plan"]
        go = summary["latest_go_no_go"]
        gate = summary["gate"]
        self.stdout.write(f"Latest closure plan: {plan.plan_reference if plan else 'None'}")
        self.stdout.write(f"Closure plan status: {plan.get_status_display() if plan else '-'}")
        self.stdout.write(f"Open critical: {gate['open_critical_count']}")
        self.stdout.write(f"Open high: {gate['open_high_count']}")
        self.stdout.write(f"Accepted risks: {gate['accepted_risk_count']}")
        self.stdout.write(f"Latest readiness pack: {gate.get('latest_readiness_pack') or '-'}")
        self.stdout.write(f"Gate: {gate['status']}")
        self.stdout.write(f"Go/no-go: {go.get_status_display() if go else 'None'}")
        self.stdout.write(f"Recommended next action: {summary['recommended_next_action']}")
