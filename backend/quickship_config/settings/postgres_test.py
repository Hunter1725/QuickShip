"""Settings for integration tests that must exercise PostgreSQL behavior."""

from .base import *  # noqa: F403
from .base import env

SECRET_KEY = "quickship-postgres-test-key"
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgresql://quickship:quickship-local@127.0.0.1:5432/quickship",
    ),
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
}
DEVELOPMENT_ANONYMOUS_API = True
