"""HTTP-level tests: real views, serializers, error handler and Postgres repository;
only the third-party providers are faked."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from routecast import container
from routecast.adapters.django_repository import DjangoTripRepository
from routecast.api.serializers import GeocodeResponseSerializer, HeatmapSerializer, TripSerializer
from routecast.application.build_heatmap import BuildHeatmap
from routecast.application.plan_trip import PlanTrip
from routecast.domain.models import LatLng, Place
from routecast.ports import NoRouteFoundError, ProviderError, ProviderUnavailableError
from routecast.tests.application.test_plan_trip import (
    EAST_WINDY,
    FAST_SNOWY,
    WEST_CALM,
    weather_by_region,
)
from routecast.tests.fakes import FakeForecaster, FakeGeocoder, FakeRouter

pytestmark = pytest.mark.django_db


class Providers:
    def __init__(self) -> None:
        self.router = FakeRouter([FAST_SNOWY, EAST_WINDY, WEST_CALM])
        self.forecaster = FakeForecaster(make=weather_by_region)
        self.geocoder = FakeGeocoder([Place("Chicago, IL", LatLng(41.883229, -87.632398))])
        self.router_error: Exception | None = None

    def routes(self, *args: Any, **kwargs: Any) -> Any:
        if self.router_error:
            raise self.router_error
        return self.router.routes(*args, **kwargs)


@pytest.fixture(autouse=True)
def providers(monkeypatch: pytest.MonkeyPatch) -> Iterator[Providers]:
    """Wire the real use cases and repository to fake providers."""
    fakes = Providers()
    repository = DjangoTripRepository()
    monkeypatch.setattr(container, "trip_repository", lambda: repository)
    monkeypatch.setattr(
        container, "plan_trip", lambda: PlanTrip(fakes, fakes.forecaster, repository)
    )
    monkeypatch.setattr(
        container, "build_heatmap", lambda: BuildHeatmap(fakes.forecaster, repository)
    )
    monkeypatch.setattr(container, "geocoder", lambda: fakes.geocoder)
    cache.clear()  # throttle counters live in the cache
    yield fakes
    cache.clear()


@pytest.fixture
def api() -> APIClient:
    return APIClient()


def trip_body(**overrides: Any) -> dict[str, Any]:
    departure = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=2)
    body = {
        "origin": {"label": "Origin, TX", "lat": 30.0, "lng": -95.0},
        "destination": {"label": "Destination, TX", "lat": 31.0, "lng": -95.0},
        "departure_at": departure.isoformat(),
        "load_weight_lb": 35_000,
        "sample_interval_mi": 10,
    }
    return {**body, **overrides}


def assert_problem(response: Any, status: int, type_: str) -> dict[str, Any]:
    assert response.status_code == status, response.content
    assert response["Content-Type"] == "application/problem+json"
    body: dict[str, Any] = response.json()
    assert body["type"] == type_
    assert body["status"] == status
    assert body["title"]
    return body


# ---------------------------------------------------------------- trips


def test_plan_trip_then_fetch_it_again(api):
    created = api.post("/api/trips/", trip_body(), format="json")

    assert created.status_code == 201, created.content
    body = created.json()
    assert TripSerializer(data=body).is_valid(), TripSerializer(data=body).errors
    assert created["Location"] == f"/api/trips/{body['id']}/"
    assert body["recommended_route_id"] == "C"
    assert [r["id"] for r in body["routes"]] == ["C", "A", "B"]
    assert body["routes"][0]["recommended"] is True
    assert body["routes"][2]["metrics"]["no_travel_mi"] > 0
    assert body["interval_mi"] == 10

    windy = body["routes"][2]
    worst = next(cp for cp in windy["checkpoints"] if cp["level"] == "NO_TRAVEL")
    assert worst["factors"]["wind"] == "NO_TRAVEL"
    assert worst["drivers"] == ["wind"]
    assert worst["load_rule"]["id"] == "wind_45_54_over_30k"
    assert worst["weather"]["wind_mph"] == 50
    assert len(windy["elapsed_s"]) > 1

    fetched = api.get(f"/api/trips/{body['id']}/")
    assert fetched.status_code == 200
    assert fetched["Cache-Control"] == "private, max-age=3600"
    assert fetched.json() == body  # persistence is lossless at API precision


def test_router_receives_the_load_as_gross_weight(api, providers):
    api.post("/api/trips/", trip_body(load_weight_lb=42_000), format="json")
    assert providers.router.calls[0].truck.gross_weight_lb == 35_000 + 42_000


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"load_weight_lb": 0}, "load_weight_lb"),
        ({"load_weight_lb": 80_001}, "load_weight_lb"),
        ({"sample_interval_mi": 15}, "sample_interval_mi"),
        ({"origin": {"label": "X", "lat": 91, "lng": 0}}, "origin"),
        ({"departure_at": "tomorrow"}, "departure_at"),
        ({"departure_at": "2020-01-01T00:00:00Z"}, "departure_at"),  # in the past
        ({"departure_at": "2099-01-01T00:00:00Z"}, "departure_at"),  # beyond 7 days
        ({"destination": {"label": "Same", "lat": 30.0, "lng": -95.0}}, "destination"),
    ],
)
def test_invalid_trip_requests(api, providers, overrides, field):
    response = api.post("/api/trips/", trip_body(**overrides), format="json")
    body = assert_problem(response, 400, "validation-error")
    assert field in body["errors"]
    assert providers.router.calls == []


def test_missing_fields_are_all_reported(api):
    body = assert_problem(api.post("/api/trips/", {}, format="json"), 400, "validation-error")
    assert set(body["errors"]) == {"origin", "destination", "departure_at", "load_weight_lb"}


def test_interval_is_optional(api):
    body = api.post("/api/trips/", trip_body(sample_interval_mi=None), format="json").json()
    assert body["interval_mi"] == 10  # chosen from the ~70 mi trip length
    assert body["request"]["sample_interval_mi"] is None


@pytest.mark.parametrize(
    ("error", "status", "type_"),
    [
        (NoRouteFoundError("No truck route connects these locations"), 422, "no-route"),
        (ProviderUnavailableError("TomTom timed out."), 503, "provider-unavailable"),
        (ProviderError("TomTom rejected the API key"), 502, "provider-error"),
    ],
)
def test_provider_failures_map_to_problems(api, providers, error, status, type_):
    providers.router_error = error
    response = api.post("/api/trips/", trip_body(), format="json")
    body = assert_problem(response, status, type_)
    assert str(error) in body["detail"]
    if status == 503:
        assert response["Retry-After"] == "30"


def test_unknown_trip_is_404(api):
    assert_problem(api.get(f"/api/trips/{UUID(int=5)}/"), 404, "trip-not-found")
    assert_problem(api.get(f"/api/trips/{UUID(int=5)}/heatmap/"), 404, "trip-not-found")


def test_malformed_json_and_wrong_method(api):
    response = api.post("/api/trips/", "{nope", content_type="application/json")
    assert_problem(response, 400, "malformed-request")
    assert_problem(api.get("/api/trips/"), 405, "method-not-allowed")


def test_trip_planning_is_throttled(api, monkeypatch):
    monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "trip_plan", "1/min")
    assert api.post("/api/trips/", trip_body(), format="json").status_code == 201
    response = api.post("/api/trips/", trip_body(), format="json")
    assert_problem(response, 429, "throttled")
    assert "Retry-After" in response


# ---------------------------------------------------------------- heatmap


def test_heatmap_for_a_trip(api, providers):
    trip_id = api.post("/api/trips/", trip_body(), format="json").json()["id"]
    calls_after_planning = len(providers.forecaster.calls)

    response = api.get(f"/api/trips/{trip_id}/heatmap/")

    assert response.status_code == 200
    body = response.json()
    assert HeatmapSerializer(data=body).is_valid(), HeatmapSerializer(data=body).errors
    assert body["hours"] == 49
    points = body["points"]
    assert len(points["lat"]) == len(points["lng"]) == len(points["levels"]) > 0
    assert {len(levels) for levels in points["levels"]} == {49}
    assert any("4" in levels for levels in points["levels"])  # the windy band
    assert response["Cache-Control"] == "private, max-age=3600"

    api.get(f"/api/trips/{trip_id}/heatmap/")  # stored: no new weather lookup
    assert len(providers.forecaster.calls) == calls_after_planning + 1


# ---------------------------------------------------------------- geocode


def test_geocode(api, providers):
    response = api.get("/api/geocode/", {"q": "chicago", "limit": 3})
    assert response.status_code == 200
    body = response.json()
    assert GeocodeResponseSerializer(data=body).is_valid()
    assert body == {"results": [{"label": "Chicago, IL", "lat": 41.883229, "lng": -87.632398}]}
    assert providers.geocoder.calls == [("chicago", 3)]


@pytest.mark.parametrize("params", [{}, {"q": "chicago", "limit": 11}, {"q": "x" * 201}])
def test_geocode_validation(api, params):
    assert_problem(api.get("/api/geocode/", params), 400, "validation-error")


# ---------------------------------------------------------------- docs


def test_openapi_schema_documents_every_endpoint(api):
    response = api.get("/api/schema/", HTTP_ACCEPT="application/json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for path in (
        "/api/trips/",
        "/api/trips/{trip_id}/",
        "/api/trips/{trip_id}/heatmap/",
        "/api/geocode/",
        "/api/health/",
    ):
        assert path in paths
    assert api.get("/api/health/").json() == {"status": "ok"}


def test_unexpected_errors_are_left_to_django(api, providers):
    providers.router_error = RuntimeError("bug")
    client = APIClient(raise_request_exception=False)
    response = client.post("/api/trips/", trip_body(), format="json")
    assert response.status_code == 500


def test_other_drf_errors_get_a_problem_slug():
    from rest_framework import exceptions

    from routecast.api.exceptions import problem_exception_handler

    not_found = problem_exception_handler(exceptions.NotFound(), {})
    assert not_found is not None
    assert not_found.data["type"] == "not-found"
    server = problem_exception_handler(exceptions.APIException(), {})
    assert server is not None
    assert server.data == {
        "type": "server-error",
        "title": "A server error occurred.",
        "status": 500,
    }
    denied = problem_exception_handler(exceptions.PermissionDenied(), {})
    assert denied is not None
    assert denied.data["type"] == "request-error"
