"""Delete stale forecast and geocode cache rows (run daily, e.g. from cron).

Stale rows are never served (freshness is checked on read), so this only keeps
the tables small. Trips and their heatmaps are snapshots and are kept.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser
from django.utils import timezone

from routecast.container import GEOCODE_CACHE_TTL
from routecast.models import ForecastCacheEntry, GeocodeCacheEntry


class Command(BaseCommand):
    help = "Delete forecast and geocode cache entries older than their time-to-live."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run", action="store_true", help="Report what would be deleted, delete nothing."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        now = timezone.now()
        stale = {
            "forecast": ForecastCacheEntry.objects.filter(
                fetched_at__lt=now - timedelta(minutes=settings.FORECAST_CACHE_TTL_MINUTES)
            ),
            "geocode": GeocodeCacheEntry.objects.filter(fetched_at__lt=now - GEOCODE_CACHE_TTL),
        }
        for name, rows in stale.items():
            if options["dry_run"]:
                self.stdout.write(f"Would delete {rows.count()} stale {name} cache entries")
            else:
                deleted, _ = rows.delete()
                self.stdout.write(f"Deleted {deleted} stale {name} cache entries")
