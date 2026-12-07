from datetime import datetime, timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from routecast.models import ForecastCacheEntry, GeocodeCacheEntry

pytestmark = pytest.mark.django_db


def make_rows(now: datetime) -> None:
    series: dict[str, list[float]] = {"wind_mph": [], "gust_mph": [], "rain_in": [], "snow_in": []}
    ForecastCacheEntry.objects.create(
        cell_key="fresh", fetched_at=now - timedelta(minutes=10), start=now, series=series
    )
    ForecastCacheEntry.objects.create(
        cell_key="stale", fetched_at=now - timedelta(hours=3), start=now, series=series
    )
    GeocodeCacheEntry.objects.create(
        query_key="fresh|5", fetched_at=now - timedelta(days=1), results=[]
    )
    GeocodeCacheEntry.objects.create(
        query_key="stale|5", fetched_at=now - timedelta(days=45), results=[]
    )


def run(*args: str) -> str:
    out = StringIO()
    call_command("purge_caches", *args, stdout=out)
    return out.getvalue()


def test_deletes_only_stale_rows():
    make_rows(timezone.now())
    output = run()
    assert "Deleted 1 stale forecast cache entries" in output
    assert "Deleted 1 stale geocode cache entries" in output
    assert list(ForecastCacheEntry.objects.values_list("cell_key", flat=True)) == ["fresh"]
    assert list(GeocodeCacheEntry.objects.values_list("query_key", flat=True)) == ["fresh|5"]


def test_dry_run_deletes_nothing():
    make_rows(timezone.now())
    output = run("--dry-run")
    assert "Would delete 1 stale forecast cache entries" in output
    assert ForecastCacheEntry.objects.count() == 2
    assert GeocodeCacheEntry.objects.count() == 2
