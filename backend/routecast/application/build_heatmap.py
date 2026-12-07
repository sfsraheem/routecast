"""Use case: the 0-48 h weather-risk heatmap along a trip's corridor (PLAN §5.4, §6.3)."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from routecast.application.errors import TripNotFoundError
from routecast.domain.corridor import corridor_lattice
from routecast.domain.forecast import HourlyForecast, floor_to_hour
from routecast.domain.risk import RiskClassifier
from routecast.domain.trip import Heatmap, HeatmapPoint
from routecast.ports import TripRepository, WeatherForecaster

UNKNOWN = "-"
_HOUR = timedelta(hours=1)


class BuildHeatmap:
    def __init__(
        self,
        forecaster: WeatherForecaster,
        repository: TripRepository,
        *,
        classifier: RiskClassifier | None = None,
        buffer_mi: float = 30.0,
        max_points: int = 300,
        hours: int = 49,
    ) -> None:
        self._forecaster = forecaster
        self._repository = repository
        self._classifier = classifier or RiskClassifier()
        self._buffer_mi = buffer_mi
        self._max_points = max_points
        self._hours = hours

    def __call__(self, trip_id: UUID) -> Heatmap:
        # A trip is a snapshot: its heatmap is built once, then served as stored.
        stored = self._repository.get_heatmap(trip_id)
        if stored is not None:
            return stored
        plan = self._repository.get(trip_id)
        if plan is None:
            raise TripNotFoundError(str(trip_id))

        corridor = corridor_lattice(
            [route.path.points for route in plan.routes], self._buffer_mi, self._max_points
        )
        start = floor_to_hour(plan.request.departure)
        forecasts = self._forecaster.hourly(corridor.cells, start, self._hours)
        load = plan.request.load_weight_lb
        heatmap = Heatmap(
            start=start,
            hours=self._hours,
            spacing_deg=corridor.spacing_deg,
            points=tuple(
                HeatmapPoint(cell.lat, cell.lng, self._levels(forecasts.get(cell), start, load))
                for cell in corridor.cells
            ),
        )
        self._repository.save_heatmap(trip_id, heatmap)
        return heatmap

    def _levels(self, forecast: HourlyForecast | None, start: datetime, load: int) -> str:
        if forecast is None:
            return UNKNOWN * self._hours
        out = []
        for h in range(self._hours):
            # Same reading rule as checkpoints: "a truck here at this hour".
            sample = forecast.at(start + h * _HOUR)
            out.append(
                UNKNOWN
                if sample is None
                else str(self._classifier.assess(sample, load).level.score)
            )
        return "".join(out)
