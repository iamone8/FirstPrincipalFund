from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Create a new, unapproved Founder-only pilot, preserving historical M31 windows."
    operation = "create_window"
