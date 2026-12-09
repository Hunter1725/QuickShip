"""Local development settings."""

import json

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK, SECRET_KEY, env

DEBUG = env.bool("DJANGO_DEBUG", default=True)
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY in backend/.env before starting Django")
ALLOWED_HOSTS = env.list(
    "DJANGO_ALLOWED_HOSTS",
    default=["localhost", "127.0.0.1"],
)
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgresql://quickship@127.0.0.1:5432/quickship",
    ),
}
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}

QUICKSHIP_DEVELOPMENT_CATALOG = json.loads(env.str("QUICKSHIP_DEVELOPMENT_CATALOG", default="{}"))
QUICKSHIP_DEVELOPMENT_CATALOG_ENABLED = True
