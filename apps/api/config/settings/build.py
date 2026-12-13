"""Settings for image builds only (collectstatic). Never used to serve traffic."""

import os
import secrets

# URL-safe, so it never starts with "$" (django-environ would read that as a
# reference to another variable and fail the build).
os.environ.setdefault("SECRET_KEY", secrets.token_urlsafe(50))
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/build.sqlite3")

from .base import *  # noqa: E402, F403
