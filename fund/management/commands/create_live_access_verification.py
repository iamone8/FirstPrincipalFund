from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Create a pending manual verification record for a Founder pilot."
    operation = "create_verification"
