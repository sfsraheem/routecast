"""Persistence models (PLAN §5.3). Trip/route tables arrive in Phase 3."""

from django.db import models


class ForecastCacheEntry(models.Model):
    """Latest hourly forecast fetched for one grid cell."""

    cell_key = models.CharField(max_length=32, primary_key=True)
    fetched_at = models.DateTimeField(db_index=True)
    start = models.DateTimeField()
    # {"wind_mph": [...], "gust_mph": [...], "rain_in": [...], "snow_in": [...]}
    series = models.JSONField()

    class Meta:
        db_table = "forecast_cache"

    def __str__(self) -> str:
        return f"{self.cell_key} @ {self.fetched_at:%Y-%m-%d %H:%M}"


class GeocodeCacheEntry(models.Model):
    query_key = models.CharField(max_length=300, primary_key=True)
    fetched_at = models.DateTimeField(db_index=True)
    # [{"label": str, "lat": float, "lng": float}, ...]
    results = models.JSONField()

    class Meta:
        db_table = "geocode_cache"

    def __str__(self) -> str:
        return self.query_key
