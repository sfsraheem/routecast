"""Settings for the test suite.

Tests must not depend on a developer's ``.env``: they always run with production
defaults (DEBUG off), exactly as in CI. Only the HTTPS redirect is disabled,
because Django's test client speaks plain HTTP.
"""

from config.settings import *  # noqa: F403

DEBUG = False
SECURE_SSL_REDIRECT = False
