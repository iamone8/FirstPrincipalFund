from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Deny further portal access by marking the pilot closing; operator must stop the tunnel manually."
    operation = "shutdown"
