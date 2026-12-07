"""Vercel build step: apply database migrations before the new deployment goes live.

Neon's Vercel integration provides a pooled ``DATABASE_URL`` (used by the app) and
a direct ``DATABASE_URL_UNPOOLED``. Migrations take locks and run DDL, so they use
the direct connection when it exists.
"""

import os

import django
from django.core.management import call_command


def main() -> None:
    direct = os.environ.get("DATABASE_URL_UNPOOLED")
    if direct:
        os.environ["DATABASE_URL"] = direct
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("DATABASE_URL is not set: connect a Postgres database (e.g. Neon) first.")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    call_command("migrate", interactive=False, verbosity=1)


if __name__ == "__main__":
    main()
