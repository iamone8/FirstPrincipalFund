from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Record operator signoff only for a passed, archived and finalised Founder pilot."
    operation = "signoff"
