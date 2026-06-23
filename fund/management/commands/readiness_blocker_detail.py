import json

from django.core.management.base import BaseCommand

from fund.readiness_closure import classify_readiness_blocker, get_open_readiness_blockers


class Command(BaseCommand):
    help = "Print open critical/high staging readiness blockers with Milestone 29 classification."

    def add_arguments(self, parser):
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        rows = []
        for blocker in get_open_readiness_blockers():
            classification = classify_readiness_blocker(blocker)
            rows.append(
                {
                    "reference": blocker.blocker_reference,
                    "title": blocker.title,
                    "severity": blocker.severity,
                    "status": blocker.status,
                    "source": blocker.source,
                    "classification": classification["classification"],
                    "recommended_handling": classification["recommended_handling"],
                    "latest_evidence": classification["latest_evidence_available"],
                }
            )
        if options["format"] == "json":
            self.stdout.write(json.dumps(rows, indent=2, default=str))
            return
        if not rows:
            self.stdout.write("No open critical/high readiness blockers.")
            return
        for row in rows:
            self.stdout.write(f"{row['reference']} [{row['severity']}/{row['status']}] {row['title']}")
            self.stdout.write(f"  source: {row['source']}")
            self.stdout.write(f"  classification: {row['classification']}")
            self.stdout.write(f"  recommended: {row['recommended_handling']}")
            self.stdout.write(f"  evidence: {row['latest_evidence'] or '-'}")
