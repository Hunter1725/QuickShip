"""Fast, isolated settings for automated tests."""

from .base import *  # noqa: F403

SECRET_KEY = "quickship-test-key"
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "quickship-tests",
        "KEY_FUNCTION": (
            "quickship.ordering.infrastructure.adapters.order_read_cache.order_cache_key"
        ),
    }
}
ORDER_READ_CACHE_TTL_SECONDS = 60
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
}
QUICKSHIP_DEVELOPMENT_CATALOG_ENABLED = True
