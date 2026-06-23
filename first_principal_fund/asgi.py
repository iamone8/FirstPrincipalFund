"""ASGI config for First Principal Fund."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "first_principal_fund.settings")

application = get_asgi_application()
