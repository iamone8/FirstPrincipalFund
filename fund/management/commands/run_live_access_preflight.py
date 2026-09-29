from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Record non-waivable machine prerequisites. Never starts a tunnel or verifies a browser."
    operation = "preflight"
