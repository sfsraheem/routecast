"""Pure translation from TomTom JSON to domain objects (no I/O, easy to test)."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import Any

from routecast.domain.geo import cumulative_miles
from routecast.domain.models import LatLng, Place, RoutePath
from routecast.ports import ProviderError

Json = Mapping[str, Any]

_DIRECTION_SUFFIX = re.compile(r"\s+[NSEW]B?$")
# A road must carry at least this share of the route to be named in its summary.
_MIN_ROAD_SHARE = 0.05
_MAX_ROADS_IN_SUMMARY = 2


def parse_routes(payload: Json) -> list[RoutePath]:
    try:
        return [_parse_route(route) for route in payload["routes"]]
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError("TomTom returned a route in an unexpected format") from exc


def _parse_route(route: Json) -> RoutePath:
    # Legs share their boundary point; TomTom's progress indices count it twice,
    # so the duplicate is kept to keep indices aligned.
    points = tuple(
        LatLng(p["latitude"], p["longitude"]) for leg in route["legs"] for p in leg["points"]
    )
    elapsed = _elapsed_per_point(
        points, route.get("progress", ()), route["summary"]["travelTimeInSeconds"]
    )
    summary = _road_summary(
        route.get("guidance", {}).get("instructions", ()), route["summary"]["lengthInMeters"]
    )
    return RoutePath(points=points, elapsed_s=elapsed, summary=summary)


def _elapsed_per_point(
    points: Sequence[LatLng], progress: Sequence[Json], total_s: float
) -> tuple[float, ...]:
    """Expand TomTom's sparse cumulative travel times to every polyline vertex.

    Between two progress entries, time is spread in proportion to distance.
    """
    last = len(points) - 1
    anchors = {0: 0.0, last: float(total_s)}
    for entry in progress:
        anchors[int(entry["pointIndex"])] = float(entry["travelTimeInSeconds"])
    indices = sorted(i for i in anchors if 0 <= i <= last)

    cum = cumulative_miles(points)
    elapsed = [0.0] * len(points)
    for i0, i1 in pairwise(indices):
        t0, t1 = anchors[i0], anchors[i1]
        span = cum[i1] - cum[i0]
        for i in range(i0, i1 + 1):
            fraction = (cum[i] - cum[i0]) / span if span > 0 else 1.0
            elapsed[i] = t0 + (t1 - t0) * fraction
    # Guard against provider rounding producing tiny decreases.
    for i in range(1, len(elapsed)):
        elapsed[i] = max(elapsed[i], elapsed[i - 1])
    return tuple(elapsed)


def _road_summary(instructions: Sequence[Json], length_m: float) -> str:
    """e.g. "via I-80 · I-76": the roads carrying the most distance, in driving order."""
    distance_by_road: dict[str, float] = defaultdict(float)
    first_seen: dict[str, int] = {}
    for i, (current, following) in enumerate(pairwise(instructions)):
        numbers = current.get("roadNumbers")
        if not numbers:
            continue
        road = _DIRECTION_SUFFIX.sub("", numbers[0])
        distance_by_road[road] += following["routeOffsetInMeters"] - current["routeOffsetInMeters"]
        first_seen.setdefault(road, i)

    major = sorted(distance_by_road, key=distance_by_road.__getitem__, reverse=True)
    major = [r for r in major if length_m and distance_by_road[r] / length_m >= _MIN_ROAD_SHARE]
    chosen = sorted(major[:_MAX_ROADS_IN_SUMMARY], key=first_seen.__getitem__)
    return f"via {' · '.join(chosen)}" if chosen else ""


def parse_places(payload: Json) -> list[Place]:
    places: list[Place] = []
    seen: set[str] = set()
    try:
        for result in payload.get("results", ()):
            address = result["address"].get("freeformAddress", "")
            name = result.get("poi", {}).get("name")
            label = f"{name}, {address}" if name else address
            if not label or label in seen:
                continue
            seen.add(label)
            position = result["position"]
            places.append(Place(label=label, position=LatLng(position["lat"], position["lon"])))
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError("TomTom returned a search result in an unexpected format") from exc
    return places
