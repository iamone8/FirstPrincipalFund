from ._three_user_pilot import ThreeUserCommand


class Command(ThreeUserCommand):
    help = "M33 shutdown: manual pilot records only; never controls Cloudflare."
    operation = "shutdown"
