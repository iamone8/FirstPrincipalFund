import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from fund.acceptance import route_matrix_csv, run_route_permission_matrix
from fund.management.commands._operations import add_actor_argument, get_actor


class Command(BaseCommand):
    help = "Run the Milestone 24 route permission matrix."

    def add_arguments(self, parser):
        add_actor_argument(parser)
        parser.add_argument("--format", choices=["text", "json"], default="text")
        parser.add_argument("--export-csv", nargs="?", const="exports/route-permission-matrix.csv", default="")
        parser.add_argument("--fail-on-error", action="store_true")

    def handle(self, *args, **options):
        actor = get_actor(options["actor_email"])
        run = run_route_permission_matrix(actor=actor)
        if options["format"] == "json":
            self.stdout.write(
                json.dumps(
                    {
                        "run_reference": run.run_reference,
                        "status": run.status,
                        "summary": run.summary,
                        "failed_routes": run.failed_routes,
                        "results": run.results,
                    },
                    default=str,
                    indent=2,
                )
            )
        else:
            self.stdout.write(f"{run.run_reference}: {run.get_status_display()}")
            self.stdout.write(run.summary)
            for row in run.results:
                if not row["passed"]:
                    self.stdout.write(self.style.ERROR(f"FAIL {row['role']} {row['path']}: expected {row['expected']} got {row['actual']}"))
        if options["export_csv"]:
            path = Path(options["export_csv"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(route_matrix_csv(run.results), encoding="utf-8")
            self.stdout.write(f"Exported CSV: {path}")
        if options["fail_on_error"] and run.failed_routes:
            raise CommandError(f"Route permission check failed: {run.failed_routes} failing row(s).")
