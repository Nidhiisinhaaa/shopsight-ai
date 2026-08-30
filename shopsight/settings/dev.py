"""Development settings. This is the default DJANGO_SETTINGS_MODULE."""

from .base import *  # noqa: F401,F403

DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "0.0.0.0", "testserver"]

# Let WhiteNoise serve static straight from the app dirs — no collectstatic in dev.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
