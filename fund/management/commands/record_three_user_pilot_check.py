from ._three_user_pilot import ThreeUserCommand


class Command(ThreeUserCommand):
    help = "M33 check: manual pilot records only; never controls Cloudflare."
    operation = "check"
