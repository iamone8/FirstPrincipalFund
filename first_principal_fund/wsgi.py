"""WSGI config for First Principal Fund."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "first_principal_fund.settings")

application = get_wsgi_application()
