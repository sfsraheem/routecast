"""Google encoded-polyline format (precision 5), used to ship and store route geometry.

A 1,000-point route shrinks from ~40 KB of JSON to ~5 KB. The frontend decodes
it with the same algorithm.
"""

from __future__ import annotations

from collections.abc import Iterable

from routecast.domain.models import LatLng

_FACTOR = 1e5


def encode(points: Iterable[LatLng]) -> str:
    out: list[str] = []
    prev_lat = prev_lng = 0
    for p in points:
        lat, lng = round(p.lat * _FACTOR), round(p.lng * _FACTOR)
        out.append(_encode_value(lat - prev_lat))
        out.append(_encode_value(lng - prev_lng))
        prev_lat, prev_lng = lat, lng
    return "".join(out)


def decode(encoded: str) -> list[LatLng]:
    points: list[LatLng] = []
    index = lat = lng = 0
    while index < len(encoded):
        d_lat, index = _decode_value(encoded, index)
        d_lng, index = _decode_value(encoded, index)
        lat, lng = lat + d_lat, lng + d_lng
        points.append(LatLng(lat / _FACTOR, lng / _FACTOR))
    return points


def _encode_value(value: int) -> str:
    value = ~(value << 1) if value < 0 else value << 1
    chunks = []
    while value >= 0x20:
        chunks.append(chr((0x20 | (value & 0x1F)) + 63))
        value >>= 5
    chunks.append(chr(value + 63))
    return "".join(chunks)


def _decode_value(encoded: str, index: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        byte = ord(encoded[index]) - 63
        index += 1
        result |= (byte & 0x1F) << shift
        shift += 5
        if byte < 0x20:
            break
    return (~(result >> 1) if result & 1 else result >> 1), index
