"""WSGI config for QuickShip."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "quickship_config.settings.local")

application = get_wsgi_application()
