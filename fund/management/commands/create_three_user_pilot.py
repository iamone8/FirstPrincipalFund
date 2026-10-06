from ._three_user_pilot import ThreeUserCommand


class Command(ThreeUserCommand):
    help = "M33 create: manual pilot records only; never controls Cloudflare."
    operation = "create"
