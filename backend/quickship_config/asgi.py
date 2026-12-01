"""ASGI config for QuickShip."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "quickship_config.settings.local")

application = get_asgi_application()
