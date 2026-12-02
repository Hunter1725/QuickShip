"""Local development settings."""

import json

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK, env

DEBUG = env.bool("DJANGO_DEBUG", default=True)
ALLOWED_HOSTS = env.list(
    "DJANGO_ALLOWED_HOSTS",
    default=["localhost", "127.0.0.1"],
)
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgresql://quickship:quickship-local@127.0.0.1:5432/quickship",
    ),
}

DEVELOPMENT_ANONYMOUS_API = env.bool("QUICKSHIP_DEVELOPMENT_ANONYMOUS_API", default=DEBUG)
if DEVELOPMENT_ANONYMOUS_API and not DEBUG:
    raise ImproperlyConfigured("Anonymous API access is allowed only when DJANGO_DEBUG is true")

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny"
        if DEVELOPMENT_ANONYMOUS_API
        else "rest_framework.permissions.IsAuthenticated"
    ],
}

QUICKSHIP_DEVELOPMENT_CATALOG = json.loads(env.str("QUICKSHIP_DEVELOPMENT_CATALOG", default="{}"))
