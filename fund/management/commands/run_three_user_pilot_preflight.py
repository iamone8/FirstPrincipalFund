from ._three_user_pilot import ThreeUserCommand


class Command(ThreeUserCommand):
    help = "M33 preflight: manual pilot records only; never controls Cloudflare."
    operation = "preflight"
