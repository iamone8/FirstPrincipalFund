from django.contrib.auth import get_user_model


DEFAULT_ACTOR_EMAIL = "founder.admin@firstprincipalfund.local"


def get_actor(email=None):
    if not email:
        email = DEFAULT_ACTOR_EMAIL
    User = get_user_model()
    try:
        return User.objects.get(email=email)
    except User.DoesNotExist:
        return None


def add_actor_argument(parser):
    parser.add_argument(
        "--actor-email",
        default=DEFAULT_ACTOR_EMAIL,
        help="Email address to attribute the auditable operation to.",
    )
