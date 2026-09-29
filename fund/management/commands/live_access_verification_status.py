from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Read Founder-only live verification status without recording manual results."
    operation = "status"
