"""Persistence models (PLAN §5.3)."""

from django.db import models


class Trip(models.Model):
    """One planning request and its outcome (a snapshot; never recomputed)."""

    id = models.UUIDField(primary_key=True)
    created_at = models.DateTimeField(db_index=True)
    origin_label = models.CharField(max_length=200)
    origin_lat = models.FloatField()
    origin_lng = models.FloatField()
    destination_label = models.CharField(max_length=200)
    destination_lat = models.FloatField()
    destination_lng = models.FloatField()
    departure_at = models.DateTimeField()
    load_weight_lb = models.PositiveIntegerField()
    requested_interval_mi = models.PositiveSmallIntegerField(null=True)  # null = auto
    interval_mi = models.PositiveSmallIntegerField()
    warnings = models.JSONField(default=list)

    class Meta:
        db_table = "trip"

    def __str__(self) -> str:
        return (
            f"{self.origin_label} → {self.destination_label} ({self.departure_at:%Y-%m-%d %H:%M})"
        )


class TripRoute(models.Model):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="routes")
    route_id = models.CharField(max_length=2)
    label = models.CharField(max_length=40)
    summary = models.CharField(max_length=120, blank=True)
    rank = models.PositiveSmallIntegerField()
    reason = models.TextField()
    # Queryable summary metrics (PLAN §3.7)
    distance_mi = models.FloatField()
    duration_s = models.FloatField()
    no_travel_mi = models.FloatField()
    severe_mi = models.FloatField()
    high_mi = models.FloatField()
    unknown_mi = models.FloatField()
    avg_risk = models.FloatField(null=True)
    max_level = models.PositiveSmallIntegerField(null=True)
    # Bulky detail
    geometry = models.TextField()  # encoded polyline of the simplified path
    elapsed_s = models.JSONField()  # seconds from departure at each geometry vertex
    checkpoints = models.JSONField()

    class Meta:
        db_table = "trip_route"
        ordering = ("rank",)
        constraints = (
            models.UniqueConstraint(fields=("trip", "route_id"), name="unique_route_per_trip"),
        )

    def __str__(self) -> str:
        return f"{self.label} (rank {self.rank})"


class TripHeatmap(models.Model):
    trip = models.OneToOneField(Trip, on_delete=models.CASCADE, primary_key=True)
    start_at = models.DateTimeField()
    hours = models.PositiveSmallIntegerField()
    spacing_deg = models.FloatField()
    points = models.JSONField()  # [[lat, lng, "0012…"], ...]

    class Meta:
        db_table = "trip_heatmap"

    def __str__(self) -> str:
        return f"Heatmap for {self.trip_id}"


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
