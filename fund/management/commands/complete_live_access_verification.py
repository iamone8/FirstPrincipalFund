from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Complete manual verification after documented shutdown and closure."
    operation = "complete"
