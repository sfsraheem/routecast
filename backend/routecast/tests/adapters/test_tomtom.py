from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx

from routecast.adapters.tomtom.geocoder import TomTomGeocoder
from routecast.adapters.tomtom.mappers import (
    _elapsed_per_point,
    _road_summary,
    parse_places,
    parse_routes,
)
from routecast.adapters.tomtom.router import TomTomRouter
from routecast.domain.geo import cumulative_miles
from routecast.domain.models import LatLng, TruckProfile
from routecast.ports import NoRouteFoundError, ProviderError, ProviderUnavailableError

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
CHICAGO = LatLng(41.8781, -87.6298)
JOLIET = LatLng(41.5250, -88.0817)
TRUCK = TruckProfile(gross_weight_lb=75_000)
ROUTE_URL = "https://api.tomtom.com/routing/1/calculateRoute/"


@pytest.fixture
def router(http_client):
    return TomTomRouter(http_client, api_key="test-key", clock=lambda: NOW)


@pytest.fixture
def geocoder(http_client):
    return TomTomGeocoder(http_client, api_key="test-key")


# ---------------------------------------------------------------- router


@respx.mock
def test_routes_parses_recorded_truck_response(router, load_fixture):
    payload = load_fixture("tomtom_route_chicago_joliet.json")
    call = respx.get(url__startswith=ROUTE_URL).mock(return_value=httpx.Response(200, json=payload))

    routes = router.routes(CHICAGO, JOLIET, NOW + timedelta(hours=2), TRUCK)

    assert len(routes) == 3
    for route, raw in zip(routes, payload["routes"], strict=True):
        assert route.duration_s == raw["summary"]["travelTimeInSeconds"]
        assert cumulative_miles(route.points)[-1] == pytest.approx(
            raw["summary"]["lengthInMeters"] / 1609.344, rel=0.01
        )
        assert route.summary.startswith("via ")
    assert routes[0].summary == "via I-55 · US-30"

    request = call.calls.last.request
    assert request.url.path.endswith("/41.878100,-87.629800:41.525000,-88.081700/json")
    params = request.url.params
    assert params["travelMode"] == "truck"
    assert params["vehicleWeight"] == str(round(75_000 * 0.45359237))
    assert params["maxAlternatives"] == "2"
    assert params["departAt"] == "2026-12-07T14:00:00Z"
    assert params.get_list("extendedRouteRepresentation") == ["distance", "travelTime"]


@respx.mock
def test_past_departure_is_sent_as_now_and_via_points_are_included(router, load_fixture):
    payload = load_fixture("tomtom_route_chicago_joliet.json")
    call = respx.get(url__startswith=ROUTE_URL).mock(return_value=httpx.Response(200, json=payload))
    via = LatLng(41.7, -87.9)

    routes = router.routes(
        CHICAGO, JOLIET, NOW - timedelta(minutes=5), TRUCK, max_routes=1, via=[via]
    )

    assert len(routes) == 1
    request = call.calls.last.request
    assert request.url.params["departAt"] == "now"
    assert request.url.params["maxAlternatives"] == "0"
    assert ":41.700000,-87.900000:" in request.url.path


@respx.mock
@pytest.mark.parametrize(
    ("status", "body", "error", "message"),
    [
        (
            400,
            {"detailedError": {"code": "NO_ROUTE_FOUND", "message": "Engine error"}},
            NoRouteFoundError,
            "No truck route",
        ),
        (401, {"detailedError": {"code": "Unauthorized"}}, ProviderError, "API key"),
        (400, {"detailedError": {"code": "BAD_INPUT"}}, ProviderError, "HTTP 400"),
        (400, None, ProviderError, "HTTP 400"),
    ],
)
def test_route_errors_are_mapped(router, status, body, error, message):
    response = httpx.Response(status, json=body) if body else httpx.Response(status, text="?")
    respx.get(url__startswith=ROUTE_URL).mock(return_value=response)
    with pytest.raises(error, match=message):
        router.routes(CHICAGO, JOLIET, NOW, TRUCK)


@respx.mock
def test_route_outage_is_unavailable(router, no_sleep):
    respx.get(url__startswith=ROUTE_URL).mock(return_value=httpx.Response(503))
    with pytest.raises(ProviderUnavailableError):
        router.routes(CHICAGO, JOLIET, NOW, TRUCK)


def test_missing_api_key_is_a_configuration_error(http_client):
    with pytest.raises(ProviderError, match="TOMTOM_API_KEY"):
        TomTomRouter(http_client, api_key="")
    with pytest.raises(ProviderError, match="TOMTOM_API_KEY"):
        TomTomGeocoder(http_client, api_key="")


def test_malformed_route_payload_is_a_provider_error():
    with pytest.raises(ProviderError, match="unexpected format"):
        parse_routes({"routes": [{"legs": []}]})


# ---------------------------------------------------------------- mappers


def test_elapsed_is_interpolated_by_distance_between_progress_entries():
    points = [LatLng(30 + i * 0.01, -95) for i in range(5)]  # equally spaced
    progress = [{"pointIndex": 2, "travelTimeInSeconds": 100}]  # endpoints omitted
    elapsed = _elapsed_per_point(points, progress, total_s=300)
    assert elapsed == pytest.approx((0, 50, 100, 200, 300))


def test_elapsed_handles_repeated_points_and_never_decreases():
    points = [LatLng(30, -95), LatLng(30.01, -95), LatLng(30.01, -95), LatLng(30.02, -95)]
    progress = [
        {"pointIndex": 1, "travelTimeInSeconds": 60},
        {"pointIndex": 2, "travelTimeInSeconds": 59},  # provider rounding glitch
    ]
    elapsed = _elapsed_per_point(points, progress, total_s=120)
    assert list(elapsed) == sorted(elapsed)
    assert elapsed[-1] == 120


def test_road_summary_names_the_longest_roads_in_driving_order():
    instructions: list[dict[str, Any]] = [
        {"routeOffsetInMeters": 0},
        {"routeOffsetInMeters": 1_000, "roadNumbers": ["I-88 W"]},
        {"routeOffsetInMeters": 30_000, "roadNumbers": ["I-80 W", "I-94 W"]},
        {"routeOffsetInMeters": 90_000, "roadNumbers": ["US-6 EB"]},
        {"routeOffsetInMeters": 91_000, "roadNumbers": ["I-88 E"]},  # same road, other way
        {"routeOffsetInMeters": 100_000},
    ]
    assert _road_summary(instructions, length_m=100_000) == "via I-88 · I-80"
    assert _road_summary([], length_m=100_000) == ""


def test_parse_places_labels_pois_and_dedupes(load_fixture):
    places = parse_places(load_fixture("tomtom_search_chicag.json"))
    labels = [p.label for p in places]
    assert labels[0] == "Chicago, IL"
    assert places[0].position == LatLng(41.883229, -87.632398)
    assert "Lincoln (Abraham) Park, N Lake Shore Dr, Chicago, IL 60614" in labels
    assert len(labels) == len(set(labels))

    duplicate = {"address": {"freeformAddress": "Chicago, IL"}, "position": {"lat": 1, "lon": 2}}
    assert len(parse_places({"results": [duplicate, duplicate]})) == 1
    with pytest.raises(ProviderError):
        parse_places({"results": [{"address": {"freeformAddress": "X"}}]})


# ---------------------------------------------------------------- geocoder


@respx.mock
def test_search_encodes_query_and_restricts_countries(geocoder, load_fixture):
    call = respx.get(url__startswith="https://api.tomtom.com/search/2/search/").mock(
        return_value=httpx.Response(200, json=load_fixture("tomtom_search_chicag.json"))
    )
    places = geocoder.search("  St. Louis,   MO ", limit=3)

    assert places[0].label == "Chicago, IL"
    request = call.calls.last.request
    assert request.url.raw_path.startswith(b"/search/2/search/St.%20Louis%2C%20MO.json")
    assert request.url.params["countrySet"] == "US,CA"
    assert request.url.params["limit"] == "3"
    assert request.url.params["typeahead"] == "true"


@respx.mock
def test_short_queries_skip_the_provider(geocoder):
    route = respx.get(url__startswith="https://api.tomtom.com/")
    assert geocoder.search(" c ") == []
    assert route.call_count == 0


@respx.mock
@pytest.mark.parametrize(("status", "message"), [(403, "API key"), (400, "HTTP 400")])
def test_search_errors(geocoder, status, message):
    respx.get(url__startswith="https://api.tomtom.com/").mock(return_value=httpx.Response(status))
    with pytest.raises(ProviderError, match=message):
        geocoder.search("chicago")
