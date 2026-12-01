"""Local development settings."""

from .base import *  # noqa: F403
from .base import env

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
