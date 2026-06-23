import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from fund.readiness_closure import regenerate_readiness_pack_after_closure, rerun_readiness_gate_after_closure


def _actor(email=None):
    qs = get_user_model().objects.filter(is_active=True, profile__role__name="Founder Admin")
    return get_user_model().objects.filter(email=email).first() if email else qs.order_by("id").first()


class Command(BaseCommand):
    help = "Rerun the staging readiness gate after closure."

    def add_arguments(self, parser):
        parser.add_argument("--generate-pack", action="store_true")
        parser.add_argument("--fail-on-critical", action="store_true")
        parser.add_argument("--actor-email", default="")
        parser.add_argument("--format", choices=["text", "json"], default="text")

    def handle(self, *args, **options):
        actor = _actor(options["actor_email"])
        gate = rerun_readiness_gate_after_closure(actor)
        pack = regenerate_readiness_pack_after_closure(actor) if options["generate_pack"] else None
        payload = {"gate": gate, "pack": pack.pack_reference if pack else ""}
        if options["format"] == "json":
            self.stdout.write(json.dumps(payload, indent=2, default=str))
        else:
            self.stdout.write(f"Gate: {gate['status']}; critical={gate['open_critical_count']}; high={gate['open_high_count']}; pack={payload['pack'] or '-'}")
        if options["fail_on_critical"] and gate["open_critical_count"]:
            raise CommandError(f"{gate['open_critical_count']} critical readiness blocker(s) remain.")
