from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Append a check actually performed by the operator. Never supply credentials or browser logs."
    operation = "record"
