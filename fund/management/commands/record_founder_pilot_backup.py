from ._live_access import LiveCommand


class Command(LiveCommand):
    help = "Link an existing verified protected backup; does not create a backup or restore data."
    operation = "backup"
