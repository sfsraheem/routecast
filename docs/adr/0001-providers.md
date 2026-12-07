# ADR 0001 — Routing, geocoding, weather and basemap providers

- Status: Accepted (2026-12-07)
- Context: docs/PLAN.md §2 (D1, D2, D4)

## Decision
| Concern | Provider | Key needed |
|---------|----------|-----------|
| Routing + geocoding | TomTom Routing API (`travelMode=truck`) + Search API | Yes (`TOMTOM_API_KEY`) |
| Weather | Open-Meteo forecast API | No |
| Basemap tiles | OpenFreeMap (`positron` style) | No |

## Why
- **TomTom** offers truck routing that respects vehicle weight, `maxAlternatives` 0–5,
  `departAt`, and per-point travel times (`progress`), which make checkpoint ETAs exact.
  Free tier: 2,500 non-tile requests/day.
- **OpenRouteService** was rejected: its hosted API only computes alternative routes for
  trips under 100 km, which rules out long-haul trucking.
- **Mapbox / Google** have no truck profile. **HERE** is a good fallback (needs a card on file).
- **Open-Meteo** needs no key, serves hourly data for many locations per request, and has
  every variable the rules need. Its free tier is non-commercial; production needs a paid plan.

## Spike findings
Verified against the live Open-Meteo API (2026-12-07):
- One request with comma-separated `latitude`/`longitude` returns a JSON **array**, one
  object per location, in request order.
- With `wind_speed_unit=mph&precipitation_unit=inch`, `hourly_units` reports `mp/h` for
  wind and `inch` for `rain`, `showers` **and `snowfall`**. The adapter still reads
  `hourly_units` and converts defensively (cm → in) rather than assuming.
- `start_hour`/`end_hour` (ISO, GMT) bound the response to the hours we need, including
  beyond the default 7 days without `forecast_days` (combining them is rejected).
- Windows ending more than ~15 days out are rejected for the whole request ("end_hour is
  out of allowed range"). The adapter clamps the window to now + 14 days, and checkpoints
  beyond that get no forecast and become `UNKNOWN`.
- A single route-plus-heatmap request for Chicago → Denver needed 71 grid cells (0.1°),
  fetched in 0.7 s. The same request from the Postgres cache took 0.01 s.

MapLibre 6 + Vite: MapLibre resolves its worker relative to its own module, which
breaks under Vite pre-bundling. Fixed in `frontend/src/lib/maplibre.ts` by importing the
worker with `?worker&url` and calling `setWorkerUrl`.

Verified against the live TomTom Routing API (2026-12-07), Chicago → Denver,
`travelMode=truck`, 75,000 lb gross, `maxAlternatives=2`, `departAt` = now + 2 h:
- **3 distinct routes** returned: 1,006 mi / 13.8 h, 1,165 mi / 16.3 h, 1,338 mi / 19.2 h.
- Polylines are dense (10–16k points per route). `extendedRouteRepresentation=distance`
  plus `=travelTime` adds a sparse `progress` array (~90–180 entries of
  `{pointIndex, distanceInMeters, travelTimeInSeconds}`, cumulative). The adapter
  interpolates per-point elapsed time from it, which is what `RoutePath.elapsed_s` needs.
- `minDeviationDistance` / `minDeviationTime` are **rejected on GET** ("not allowed in GET
  requests"). They need the POST variant of calculateRoute. Not needed for now, since the
  default request already returned 3 routes. The via-point fallback (PLAN §3.9) covers
  trips where TomTom returns fewer.
