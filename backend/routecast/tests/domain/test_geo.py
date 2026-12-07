import pytest

from routecast.domain.geo import (
    cumulative_miles,
    destination_point,
    haversine_mi,
    initial_bearing_deg,
    point_along,
    polyline_overlap,
    snap_to_grid,
    value_along,
)
from routecast.domain.models import LatLng
from routecast.tests.factories import MILES_PER_DEGREE_LAT

CHICAGO = LatLng(41.8781, -87.6298)
DENVER = LatLng(39.7392, -104.9903)


def test_haversine_known_distance():
    assert haversine_mi(CHICAGO, DENVER) == pytest.approx(920, abs=5)
    assert haversine_mi(CHICAGO, CHICAGO) == 0


def test_one_degree_of_latitude():
    assert haversine_mi(LatLng(10, 0), LatLng(11, 0)) == pytest.approx(MILES_PER_DEGREE_LAT)


def test_cumulative_miles_follows_the_polyline():
    pts = [LatLng(0, 0), LatLng(1, 0), LatLng(1, 0), LatLng(2, 0)]  # includes a repeated point
    cum = cumulative_miles(pts)
    assert cum[0] == 0
    assert cum[1] == pytest.approx(MILES_PER_DEGREE_LAT)
    assert cum[2] == cum[1]
    assert cum[3] == pytest.approx(2 * MILES_PER_DEGREE_LAT)


def test_point_and_value_along_interpolate_and_clamp():
    pts = [LatLng(0, 0), LatLng(1, 0), LatLng(1, 0), LatLng(2, 0)]
    cum = cumulative_miles(pts)
    secs = [0.0, 100.0, 160.0, 260.0]  # 60 s stop at the repeated point
    half = cum[1] / 2

    assert point_along(pts, cum, half).lat == pytest.approx(0.5)
    assert value_along(cum, secs, half) == pytest.approx(50)
    assert point_along(pts, cum, -5) == pts[0]
    assert point_along(pts, cum, cum[-1] + 5) == pts[-1]
    assert value_along(cum, secs, cum[-1]) == 260
    # Halfway along the last segment: interpolates from the end of the stop.
    assert value_along(cum, secs, cum[2] + half) == pytest.approx(210)


def test_snap_to_grid():
    cell = snap_to_grid(LatLng(41.8781, -87.6298))
    assert (cell.lat, cell.lng) == (41.9, -87.6)
    assert cell.key == "41.90,-87.60"
    assert cell.as_latlng() == LatLng(41.9, -87.6)
    assert snap_to_grid(LatLng(41.8781, -87.6298), step_deg=0.25).key == "42.00,-87.75"


def test_snap_to_grid_rejects_bad_step():
    with pytest.raises(ValueError, match="positive"):
        snap_to_grid(CHICAGO, step_deg=0)


@pytest.mark.parametrize(("lat", "lng"), [(91, 0), (-91, 0), (0, 181), (0, -181)])
def test_latlng_validates_range(lat, lng):
    with pytest.raises(ValueError, match="out of range"):
        LatLng(lat, lng)


@pytest.mark.parametrize(
    ("to", "bearing"),
    [(LatLng(31, -95), 0), (LatLng(30, -94), 90), (LatLng(29, -95), 180), (LatLng(30, -96), 270)],
)
def test_initial_bearing(to, bearing):
    assert initial_bearing_deg(LatLng(30, -95), to) == pytest.approx(bearing, abs=0.5)


@pytest.mark.parametrize("bearing", [0, 45, 135, 270])
def test_destination_point_travels_the_requested_distance(bearing):
    start = LatLng(39.74, -104.99)
    end = destination_point(start, bearing, 120)
    assert haversine_mi(start, end) == pytest.approx(120, rel=1e-6)
    angle_error = (initial_bearing_deg(start, end) - bearing + 180) % 360 - 180
    assert angle_error == pytest.approx(0, abs=0.01)  # 359.999 vs 0 counts as equal


def test_destination_point_wraps_the_antimeridian():
    assert destination_point(LatLng(0, 179.9), 90, 50).lng < -179


def test_polyline_overlap():
    line = [LatLng(30 + i * 0.005, -95) for i in range(200)]
    shifted = [LatLng(p.lat, -94.5) for p in line]
    half = line[:100]
    assert polyline_overlap(line, line) == 1.0
    assert polyline_overlap(line, half) == 1.0  # measured against the shorter line
    assert polyline_overlap(line, shifted) == 0.0
    assert polyline_overlap(line, []) == 0.0
