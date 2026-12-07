"""Simplification, encoded polylines and the heatmap corridor lattice."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from routecast import polyline
from routecast.domain.corridor import corridor_lattice
from routecast.domain.geo import haversine_mi
from routecast.domain.models import LatLng, RoutePath
from routecast.domain.simplify import simplify_route
from routecast.tests.factories import bulged_route, straight_route

# ---------------------------------------------------------------- simplify


def test_straight_line_collapses_to_its_endpoints():
    route = straight_route(100, step_mi=0.5)
    simple = simplify_route(route, tolerance_mi=0.05)
    assert simple.points == (route.points[0], route.points[-1])
    assert simple.elapsed_s == (0, route.duration_s)


def test_corners_beyond_tolerance_are_kept_with_their_etas():
    route = bulged_route(-94.5, steps=200)  # sharp turn at the midpoint
    simple = simplify_route(route, tolerance_mi=0.05)
    assert route.points[100] in simple.points
    i = simple.points.index(route.points[100])
    assert simple.elapsed_s[i] == route.elapsed_s[100]
    assert len(simple.points) < len(route.points)


def test_wiggles_below_tolerance_are_dropped_and_above_are_kept():
    # A zig-zag with ~0.02 mi amplitude around a straight north-bound line.
    route = RoutePath(
        points=tuple(LatLng(30 + i * 0.001, -95 + 0.0004 * (i % 2)) for i in range(300)),
        elapsed_s=tuple(float(i) for i in range(300)),
    )
    assert len(simplify_route(route, tolerance_mi=0.1).points) == 2
    assert len(simplify_route(route, tolerance_mi=0.005).points) > 250


def test_no_op_cases_return_the_same_route():
    route = straight_route(10)
    assert simplify_route(route, 0) is route
    two = RoutePath(points=route.points[:2], elapsed_s=route.elapsed_s[:2])
    assert simplify_route(two, 1) is two


def test_loops_keep_the_far_point():
    start = LatLng(30, -95)
    loop = RoutePath(
        points=(start, LatLng(30.5, -95), LatLng(30.5, -94.5), start),
        elapsed_s=(0, 10, 20, 30),
    )
    assert LatLng(30.5, -95) in simplify_route(loop, 0.1).points


# ---------------------------------------------------------------- polyline


def test_google_reference_example():
    points = [LatLng(38.5, -120.2), LatLng(40.7, -120.95), LatLng(43.252, -126.453)]
    assert polyline.encode(points) == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    assert polyline.decode("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == points
    assert polyline.encode([]) == ""
    assert polyline.decode("") == []


@given(
    st.lists(
        st.tuples(st.floats(-89, 89), st.floats(-179, 179)).map(lambda t: LatLng(*t)),
        max_size=50,
    )
)
def test_round_trip_is_exact_to_five_decimals(points):
    decoded = polyline.decode(polyline.encode(points))
    assert len(decoded) == len(points)
    for a, b in zip(points, decoded, strict=True):
        assert b.lat == pytest.approx(a.lat, abs=6e-6)
        assert b.lng == pytest.approx(a.lng, abs=6e-6)
    assert polyline.encode(decoded) == polyline.encode(points)  # stable once quantised


# ---------------------------------------------------------------- corridor


def test_corridor_covers_both_sides_of_the_route_within_the_buffer():
    route = straight_route(300)  # due north along lng -95
    corridor = corridor_lattice([route.points], buffer_mi=30, max_points=10_000)

    assert corridor.spacing_deg == 0.1
    lngs = [c.lng for c in corridor.cells]
    assert min(lngs) < -95.3  # ~30 mi west
    assert max(lngs) > -94.7  # ~30 mi east
    for cell in corridor.cells:
        nearest = min(haversine_mi(cell.as_latlng(), p) for p in route.points[::5])
        assert nearest <= 30 + 10  # buffer plus snapping/sampling slack
    assert len(set(corridor.cells)) == len(corridor.cells)


def test_spacing_grows_until_the_point_budget_fits():
    route = straight_route(1000)
    small = corridor_lattice([route.points], buffer_mi=30, max_points=150)
    assert small.spacing_deg > 0.1
    assert len(small.cells) <= 150


def test_overlapping_routes_share_points():
    a = bulged_route(-95.0)
    one = corridor_lattice([a.points], 30, 10_000)
    same_twice = corridor_lattice([a.points, a.points], 30, 10_000)
    assert one.cells == same_twice.cells


def test_degenerate_inputs():
    assert corridor_lattice([], 30, 100).cells == ()
    assert corridor_lattice([[LatLng(30, -95)]], 30, 100).cells == ()
    huge = corridor_lattice([straight_route(2000).points], 30, max_points=1)
    assert huge.spacing_deg == 1.0  # coarsest available, even if over budget
    with pytest.raises(ValueError, match="spacing"):
        corridor_lattice([straight_route(10).points], 30, 100, spacings_deg=())
