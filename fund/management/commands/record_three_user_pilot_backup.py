from ._three_user_pilot import ThreeUserCommand


class Command(ThreeUserCommand):
    help = "M33 backup: manual pilot records only; never controls Cloudflare."
    operation = "backup"
