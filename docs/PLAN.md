# Routecast — Implementation Plan

> Status: **Complete**: all eight phases (P0–P7) shipped. Drafted 2026-12-07; the
> "as built" notes in §4–§6 record where the build departed from the draft, and why.
> Stack: React + TypeScript (Vite) · Django + DRF · PostgreSQL

Routecast helps a truck driver pick the safest route between two places. It takes the forecast
weather at the time the truck will actually reach each part of the route, applies the rules for
weather and load, and weighs that risk against travel time.

---

## 1. Scope

### In scope (v1)
| # | Requirement | Where it lives |
|---|-------------|----------------|
| R1 | Input: origin, destination, departure date/time, load weight | `TripForm` → `POST /api/trips` |
| R2 | 3 route options from a routing API | `Router` port → TomTom adapter (+ fallback) |
| R3 | Weather sampled every 10 / 25 / 50 mi at the truck's ETA | `domain/sampling.py` + `WeatherForecaster` port |
| R4 | Risk from the weather thresholds and load rules | `domain/risk/*` |
| R5 | Recommendation: severe miles → high miles → average risk → time | `domain/recommendation.py` |
| R6 | Map showing routes, checkpoints, risk, ETAs and summaries | `MapView`, `RouteCards`, `CheckpointPopup` |
| R7 | Corridor weather heatmap with a 0–48 h slider | `GET /api/trips/{id}/heatmap` + `HeatmapLayer` + `TimeSlider` |

### Not in v1 (written down so nobody assumes they're in)
- Hours-of-service breaks (30-min / 10-h rest). ETAs assume continuous driving at the provider's traffic-aware speeds. This is the best candidate for v2.
- Live GPS tracking or re-routing, user accounts, a mobile app.
- Hazards that aren't in the rule table: ice, fog/visibility, temperature.
- Our own routing engine (not required by the brief).

---

## 2. Proposed decisions (need your sign-off)

| ID | Decision | Proposal | Why | Alternatives considered |
|----|----------|----------|-----|-------------------------|
| D1 | Routing + geocoding | **TomTom** Routing + Search APIs (one key) | Has a real truck mode (`travelMode=truck`, `vehicleWeight`, `vehicleCommercial`), `maxAlternatives` 0–5, `departAt` for traffic predicted at departure time, and a per-point `progress` array (distance and travel time) that makes ETAs exact. The free tier allows 2,500 non-tile requests a day. | **OpenRouteService**: the hosted API only computes alternatives for trips under 100 km, so it can't serve long-haul trips. **HERE v8**: good truck routing, but the free tier needs a card on file. **Mapbox / Google**: no truck profile. |
| D2 | Weather | **Open-Meteo** forecast API | No key, hourly data out to 16 days, many locations per request, and `wind_speed_10m`, `wind_gusts_10m`, `rain`, `showers` and `snowfall` are all available. | OpenWeather One Call (paid after 1k calls a day). Tomorrow.io (stricter quotas). |
| D3 | Database | **PostgreSQL 16+** in Docker; JSONB for bulky payloads | Strong JSONB support and timezone-aware timestamps. PostGIS can be added later if we need spatial queries. | MySQL 8 would also work; Postgres JSONB is more convenient here. |
| D4 | Map engine | **MapLibre GL JS** via `react-map-gl` + OpenFreeMap basemap (no key) | Everything is drawn on the GPU in WebGL, including the native heatmap layer. Moving the slider only changes a paint property, so there's no re-upload and scrubbing stays at 60 fps. | Leaflet + leaflet.heat (canvas, noticeably less smooth), deck.gl (more than we need). |
| D5 | Frontend | React 19 + TS + Vite, TanStack Query (server state), Zustand (UI state), Tailwind | Small and fast. Server state and UI state are kept separate. | Redux Toolkit (more boilerplate than this app needs). |
| D6 | Backend | Django 5.2 LTS + DRF + drf-spectacular (OpenAPI), httpx, pytest | Matches the brief. OpenAPI lets us generate the frontend's TypeScript types. | Async DRF (`adrf`). Instead, plain sync views run provider calls in parallel with a thread pool. |
| D7 | Sampling interval | User picks **10 / 25 / 50 mi**. The default is chosen from trip length (≤300 mi → 10, ≤1,000 → 25, else 50). | The brief doesn't make the interval an input, so "auto" plus a manual override covers both readings. | Fixed 10 mi (too many weather calls on long trips). |
| D8 | Wind metric | Classify on **sustained** `wind_speed_10m`; show gusts for information | The thresholds (55 mph = No Travel) match the scale of sustained wind; using gusts would mark most storms No Travel. | Gusts, or a blend. **Your call.** |
| D9 | "Severe miles" | **Severe or worse** (Severe + No Travel). Routes with any No-Travel miles always rank below routes with none. | A route with a No-Travel stretch shouldn't beat a route that only has Severe miles. | Count No Travel separately and ignore it in ranking (unsafe). |
| D10 | Heatmap time base | Slider runs **T+0 … T+48 h from departure**. Truck markers show where each route's truck would be at that hour. | Ties the heatmap directly to the trip. | Slider from "now". |
| D11 | Time zones | UTC everywhere in the backend. Departure is entered in the browser's local time and sent as ISO-8601 with an offset. ETAs are shown in local time with the zone abbreviation. | Avoids a whole class of DST and time-zone bugs. | — |
| D12 | Units | Imperial (mi, mph, in/hr, lb) end to end. Convert at adapter boundaries only (TomTom kg/m, Open-Meteo cm). | The rules are written in imperial units. | — |

---

## 3. Domain rules — the brief turned into exact rules

### 3.1 Risk levels
| Level | Score | Color |
|-------|-------|-------|
| `LOW` | 0 | green |
| `MODERATE` | 1 | yellow |
| `HIGH` | 2 | orange |
| `SEVERE` | 3 | red |
| `NO_TRAVEL` | 4 | dark purple |
| `UNKNOWN` | – | gray (ETA beyond the forecast horizon, or provider error) |

### 3.2 Thresholds (half-open intervals, so every value falls in exactly one band)
| Factor | Low | Moderate | High | Severe | No Travel |
|--------|-----|----------|------|--------|-----------|
| Wind (mph) | `< 25` | `[25, 35)` | `[35, 45)` | `[45, 55)` | `≥ 55` |
| Rain (in/hr) | `< 0.10` | `[0.10, 0.25)` | `[0.25, 0.50)` | `[0.50, 1.00]` | `> 1.00` |
| Snow (in/hr) | `< 0.5` | `[0.5, 1.0)` | `[1.0, 2.0)` | `[2.0, 3.0]` | `> 3.0` |

- "25–34 mph" is read as `[25, 35)`, so 34.6 mph is Moderate rather than falling into a gap.
- Where the brief's ranges overlap (rain 0.25, 0.50; snow 1.0, 2.0), the boundary value goes to the **higher** band.
- Rain and snow say "over" for No Travel, so exactly 1.00 in/hr rain and exactly 3.0 in/hr snow are **Severe**.
- Rain = `rain + showers`. Snow = `snowfall` converted to inches. Both are Open-Meteo's preceding-hour totals, which equal an in/hr rate.
- The thresholds are stored as **data** (a table of bands), not as if/else chains. That makes them easy to audit, and each boundary gets its own parametrized test.

### 3.3 Load rules (adjust the wind level only)
| Wind | Load | Result |
|------|------|--------|
| `≥ 55` | any | `NO_TRAVEL` |
| `[45, 55)` | `> 30,000 lb` | `NO_TRAVEL` |
| `[35, 45)` | `> 40,000 lb` | `SEVERE` |

`wind_level = max(base_wind_level, load_rule_level)`. Exactly 30,000 lb and exactly 40,000 lb do **not** trigger a rule, because the brief says ">".

### 3.4 Checkpoint level
`level = max(wind_level, rain_level, snow_level)`. We also store **which factors drove the level** (for example `["wind:load_rule_45_30k"]`) so the UI can explain every rating.

### 3.5 Checkpoints and ETAs
1. Walk the full-resolution route polyline using cumulative haversine distance.
2. Place checkpoints at mile 0, every N miles, and the destination. A trip shorter than N miles gets the origin and destination only.
3. ETA = `departure + t(d)`. `t(d)` is interpolated linearly from TomTom's per-point cumulative travel times.

### 3.6 Looking up the forecast for a checkpoint
- Each checkpoint's coordinates are snapped to a **0.1° grid cell** (≤ ~3.5 mi offset) before calling the weather API. Routes overlap a lot, so this lets them share forecasts and the cache.
- Precipitation and snow use the hourly bucket whose preceding hour **contains** the ETA (ceil to the hour). Wind uses the **nearest** hour, since it's an instantaneous value.
- An ETA beyond the forecast horizon gives `UNKNOWN`. Its miles are excluded from the averages, and the route is flagged with a warning.

### 3.7 Route metrics
Each checkpoint covers the miles **halfway to each neighbouring checkpoint** (the first one starts at mile 0, the last one ends at the destination). The covered miles always add up to the route length.
- `no_travel_mi` = miles covered by No-Travel checkpoints
- `severe_mi` = miles covered by Severe **or worse** checkpoints (D9)
- `high_mi` = miles covered by High checkpoints
- `avg_risk` = Σ(score × miles) / known miles (distance-weighted)
- `duration_s`, `distance_mi`, `arrival_at`

### 3.8 Recommendation
The routes are sorted by the tuple `(no_travel_mi > 0, severe_mi, high_mi, round(avg_risk, 2), duration_s)` and the first one is recommended. This follows the brief's priority order exactly; the only addition is the No-Travel check from D9.
Miles are rounded to 0.1 mi before comparing, so floating-point noise can't decide the winner.
Each route gets a generated **reason** that names the deciding criterion, for example:
*"Recommended: 0 severe mi vs 75 on Route A; adds 24 min."*
If every route has No-Travel miles, the best one is still shown, with a prominent "No safe route at this departure time" warning.

### 3.9 Making sure there are always 3 routes
TomTom is asked for `maxAlternatives=2` (plus deviation thresholds so the alternatives differ meaningfully). If fewer than 3 distinct routes come back:
1. Generate via-point alternatives: route through points offset perpendicular to the main route's midpoint, at ±15% of the route length.
2. Drop near-duplicates (more than 90% shared distance).
3. If fewer than 3 still remain, return what we have and add a warning. The app never invents a route.

---

## 4. Architecture

### 4.1 Overview
```mermaid
flowchart LR
  subgraph Browser
    UI[React UI<br/>TripForm · RouteCards · MapView · TimeSlider]
  end
  subgraph Django
    API[DRF API layer<br/>serializers · views · error mapping]
    APP[Application use cases<br/>PlanTrip · BuildHeatmap]
    DOM[Domain - pure Python<br/>sampling · risk · scoring · recommendation]
    PORTS{{Ports - Protocols<br/>Geocoder · Router · WeatherForecaster · ForecastCache}}
    ADP[Adapters<br/>TomTom · Open-Meteo · CachedForecaster]
    DB[(PostgreSQL)]
  end
  TT[(TomTom APIs)]
  OM[(Open-Meteo)]

  UI -- JSON/HTTPS --> API --> APP --> DOM
  APP --> PORTS
  ADP -. implements .-> PORTS
  ADP --> TT
  ADP --> OM
  ADP --> DB
  APP --> DB
```

### 4.2 Layers (hexagonal / ports and adapters)
| Layer | May import | Must not import |
|-------|-----------|-----------------|
| `domain/` | stdlib only | Django, httpx, adapters |
| `ports.py` | domain | anything concrete |
| `application/` | domain, ports | adapters, Django ORM |
| `adapters/` | ports, domain, httpx, Django ORM | api |
| `api/` | application, serializers | adapters directly |
| `container.py` (composition root) | everything | — |

These boundaries are checked in CI with `import-linter`.

### 4.3 How the design follows SOLID
| Principle | How it shows up here |
|-----------|---------------------|
| **S**ingle responsibility | `CheckpointSampler`, `RiskClassifier`, `RouteScorer`, `RouteRecommender`, `TomTomRouter`, `OpenMeteoForecaster` each do one thing. Views only translate HTTP. |
| **O**pen/closed | Thresholds and load rules are data and strategy objects. Adding a hazard such as ice, or a new load rule, means adding a band or rule rather than editing the classifier. A new provider is a new adapter. |
| **L**iskov substitution | Every `WeatherForecaster` (Open-Meteo, cached, in-memory fake) passes the same **contract test suite**. |
| **I**nterface segregation | Small, separate ports (`Geocoder`, `Router`, `WeatherForecaster`, `ForecastCache`) rather than one "MapsClient". |
| **D**ependency inversion | Use cases depend on Protocols. The real implementations are wired in `container.py` from settings. Tests inject fakes. |

Other principles we'll follow: twelve-factor config (env vars, `.env.example`), immutable domain value objects (frozen dataclasses), pure functions in the domain, TDD for domain logic, and type checking (mypy / tsc strict).

### 4.4 Request flow — `POST /api/trips`
1. Validate the input. Departure must be between `now − 1 h` and `now + 7 d`; load must be 1–80,000 lb; origin and destination must differ.
2. *(As built: the client always sends coordinates picked from autocomplete via `GET /api/geocode/`, so planning never geocodes free text.)*
3. `Router.routes(origin, dest, depart_at, truck_profile)` → up to 3 `RoutePath`s, with the fallback from §3.9.
4. Sample checkpoints and ETAs for each route (pure domain code).
5. Collect the grid cells across all routes, dedupe them, and call `WeatherForecaster.hourly(cells, window)`. This goes through the DB cache with a 60-min TTL, and cache misses are sent to Open-Meteo in parallel batches of 50 locations.
6. Classify → score → recommend → build reasons.
7. Save the `TripPlan` and `RouteOption` rows, then return the response.
8. The frontend then calls `GET /api/trips/{id}/heatmap` separately. Routes appear first and the heatmap streams in after, so the page feels faster.

### 4.5 Quotas, caching and resilience
- **Forecast cache** (Postgres): keyed by `cell_key` with a 60-min TTL, because forecasts refresh roughly hourly.
- **Geocode cache**: normalized query, 30-day TTL. The frontend debounces autocomplete by 300 ms.
- **httpx clients**: timeouts, plus 2 retries with jittered backoff on 429/5xx.
- **DRF throttling** on `POST /api/trips` protects the provider quotas.
- **Errors**: provider errors map to domain exceptions, and those map to RFC 7807 problem+json with friendly messages, for example "Weather service unavailable, try again in a minute".
- **API keys stay on the server.** The browser never sees the TomTom key; autocomplete goes through our backend.

---

## 5. Backend design

### 5.1 Layout
```
backend/
├── pyproject.toml            # ruff, mypy, pytest config
├── manage.py
├── config/                   # settings (django-environ), urls, wsgi/asgi
└── routecast/
    ├── domain/
    │   ├── models.py         # LatLng, RoutePath, Checkpoint, WeatherSample, RiskAssessment, RouteMetrics
    │   ├── geo.py            # haversine, cumulative distance, interpolate_along, perpendicular_offset
    │   ├── sampling.py       # CheckpointSampler (+ ETA interpolation)
    │   ├── risk/
    │   │   ├── levels.py     # RiskLevel enum (ordered, scored)
    │   │   ├── thresholds.py # band tables (data)
    │   │   ├── load_rules.py # LoadRule strategies (data)
    │   │   └── classifier.py # RiskClassifier
    │   ├── scoring.py        # RouteScorer (mile attribution, metrics)
    │   └── recommendation.py # RouteRecommender + reason builder
    ├── ports.py              # Protocols
    ├── application/
    │   ├── plan_trip.py      # PlanTrip use case
    │   ├── build_heatmap.py  # corridor lattice + 49 hourly frames
    │   └── dto.py
    ├── adapters/
    │   ├── tomtom/           # geocoder.py, router.py, mappers.py
    │   ├── open_meteo/       # forecaster.py (batching, unit normalization)
    │   ├── cache.py          # CachedForecaster (decorator) backed by ORM
    │   └── alternatives.py   # via-point fallback generator
    ├── api/                  # serializers.py, views.py, urls.py, exceptions.py
    ├── models.py             # Django ORM (persistence only)
    ├── container.py          # composition root
    └── tests/                # domain/ · application/ · adapters/ (recorded fixtures) · api/
```

### 5.2 Ports (sketch)
```python
class Geocoder(Protocol):
    def search(self, query: str, limit: int = 5) -> list[Place]: ...

class Router(Protocol):
    def routes(self, origin: LatLng, dest: LatLng, depart_at: datetime,
               truck: TruckProfile, max_routes: int = 3) -> list[RoutePath]: ...

class WeatherForecaster(Protocol):
    def hourly(self, cells: Sequence[GridCell], start: datetime,
               hours: int) -> Mapping[GridCell, HourlySeries]: ...
```

### 5.3 Data model
| Table | Key columns | Notes |
|-------|-------------|-------|
| `trip_plan` | `id uuid PK`, origin/destination label + lat/lng, `departure_at timestamptz`, `load_weight_lb int`, `sample_interval_mi smallint`, `recommended_route_id`, `warnings jsonb`, `created_at` | One row per planning request. Each has a shareable URL `/trips/{id}`. |
| `route_option` | `id`, `trip_id FK`, `label`, `rank`, `is_recommended`, `distance_mi`, `duration_s`, `no_travel_mi`, `severe_mi`, `high_mi`, `avg_risk`, `geometry text` (encoded polyline), `checkpoints jsonb`, `reason` | The summary columns can be queried. The bulky checkpoint list is stored as JSONB. |
| `trip_heatmap` | `trip_id PK/FK`, `start_at`, `spacing_deg`, `frames jsonb` | Built lazily the first time it's requested. |
| `forecast_cache` | `cell_key PK`, `fetched_at`, `series jsonb` | TTL check at read time. A periodic management command purges stale rows. |
| `geocode_cache` | `query_norm PK`, `results jsonb`, `fetched_at` | |

### 5.4 API contract (v1, as built in Phase 3)
The OpenAPI schema at `/api/schema/` is the source of truth; Swagger UI is at `/api/docs/`.

| Method | Path | Purpose | Errors (problem+json) |
|--------|------|---------|-----------------------|
| `GET` | `/api/geocode/?q=&limit=` | Autocomplete (proxied, cached 30 d) | 400, 429, 502, 503 |
| `POST` | `/api/trips/` | Plan a trip → 201 + `Location` | 400, 422 no route, 429, 502, 503 |
| `GET` | `/api/trips/{id}/` | Reload a saved plan (immutable snapshot, `Cache-Control: max-age=3600`) | 404 |
| `GET` | `/api/trips/{id}/heatmap/` | Corridor grid + 49 hourly risk frames (built once, then stored) | 404, 502, 503 |
| `GET` | `/api/health/` | Liveness | — |

Request (`POST /api/trips/`):
```jsonc
{
  "origin":      { "label": "Chicago, IL", "lat": 41.8781, "lng": -87.6298 },
  "destination": { "label": "Denver, CO",  "lat": 39.7392, "lng": -104.9903 },
  "departure_at": "2026-12-08T08:00:00-06:00",   // offset required for an unambiguous ETA
  "load_weight_lb": 42000,                        // 1-80,000
  "sample_interval_mi": 25                        // 10 | 25 | 50 | null (auto)
}
```

Response (trimmed):
```jsonc
{
  "id": "…", "created_at": "…", "request": { … }, "interval_mi": 50,
  "recommended_route_id": "A", "warnings": [],
  "routes": [{                                    // best first
    "id": "A", "label": "Route A", "summary": "via I-80 · I-76",
    "rank": 1, "recommended": true,
    "reason": "Equal weather risk; fastest by 2 h 31 min.",
    "distance_mi": 1003.6, "duration_s": 49680,
    "departure_at": "…Z", "arrival_at": "…Z",
    "metrics": { "no_travel_mi": 0, "severe_mi": 0, "high_mi": 0, "unknown_mi": 0,
                 "avg_risk": 0.0, "max_level": "LOW" },
    "geometry": "<encoded polyline, ~500 vertices>",
    "elapsed_s": [0, 73, …],                      // per vertex: truck position at any hour
    "checkpoints": [{
      "index": 1, "mile": 50, "lat": 41.6, "lng": -88.9, "eta": "…Z",
      "covers_from_mi": 25, "covers_to_mi": 75, "level": "MODERATE",
      "weather": { "wind_mph": 31.2, "gust_mph": 44.0, "rain_in_hr": 0.02, "snow_in_hr": 0 },
      "factors": { "wind": "MODERATE", "rain": "LOW", "snow": "LOW" },
      "drivers": ["wind"],
      "load_rule": null                           // or { "id": "wind_35_44_over_40k", "description": "…" }
    }]
  }]
}
```

Heatmap (`GET /api/trips/{id}/heatmap/`), columnar so it maps straight onto a GeoJSON source:
```jsonc
{ "trip_id": "…", "start_at": "2026-12-08T14:00:00Z", "hours": 49, "spacing_deg": 0.45,
  "points": { "lat": [41.4, …], "lng": [-88.2, …], "levels": ["0001112223333221100…", …] } }
```

**Heatmap corridor lattice.** For each route, take a point every *S* miles. At each one, add points at perpendicular offsets of −B … +B miles (B = 30 mi), snap them to the *S* grid and dedupe. *S* grows from 0.1° until the lattice fits the point budget. Each point's 49 frames use the **same** `RiskClassifier` and reading rule as checkpoints, with the trip's load weight.

*Point budget (Phase 3 measurement):* Open-Meteo counts **every location as one API call** (free tier: 600/min, 10,000/day). So the budget defaults to **300** (`HEATMAP_MAX_POINTS`), not 600. Chicago → Denver with three diverging routes then gets 296 points at 0.45° (~31 mi) spacing. Planning plus heatmap costs ~370 calls on a cold cache, so ~25 fresh long trips a day on the free tier. On a paid plan, `HEATMAP_MAX_POINTS=1000` gives ~0.25°.

*Snapshots:* a trip and its heatmap reflect the forecast at planning time and are never recomputed. Re-planning gives fresh weather.

---

## 6. Frontend design

### 6.1 Layout
```
┌──────────────────────────────────────────────────────────────────────┐
│ Routecast                                          [Legend] [Layers] │
├──────────────────┬───────────────────────────────────────────────────┤
│ Trip form        │                                                   │
│ origin ▸ dest    │            MAP (MapLibre, WebGL)                  │
│ depart · load    │   routes colored by checkpoint risk               │
│ interval 10|25|50│   checkpoint dots → popup (ETA, wind/rain/snow,   │
│ [Plan route]     │   level, which rule fired)                        │
├──────────────────┤   heatmap overlay · truck markers at slider hour  │
│ ★ Route B  REC   │                                                   │
│   15h22 · 0 sev  │                                                   │
│ Route A          │  ┌─────────────────────────────────────────────┐  │
│ Route C          │  │ ▶  ━━━━━━━━●━━━━━━━━━━━━  T+14h · Tue 04:00  │  │
├──────────────────┤  └─────────────────────────────────────────────┘  │
│ Checkpoint table │                                                   │
└──────────────────┴───────────────────────────────────────────────────┘
```
On mobile, the sidebar becomes a bottom sheet and the map stays full-screen.

### 6.2 Structure
```
frontend/src/
├── api/            # client.ts, generated types (openapi-typescript), query hooks
├── features/
│   ├── trip-form/  # TripForm, PlaceAutocomplete, validation (zod)
│   ├── routes/     # RouteCards, RouteCard, CheckpointTable, recommendation banner
│   ├── map/        # MapView, layers/ (routes, checkpoints, trucks), CheckpointPopup
│   └── heatmap/    # HeatmapLayer, TimeSlider, useForecastHour
├── lib/            # risk scale & colors, formatters (duration, distance, tz), polyline decode
├── store/          # Zustand: selectedRouteId, hoveredCheckpoint, hour, playing, layers
└── App.tsx
```

### 6.3 Keeping the map and slider fast (40% of the grade)
- **Everything on the map is a GeoJSON source drawn in WebGL**: routes, checkpoints and truck markers. We don't create React DOM markers, which get slow at hundreds of points.
- Each route is split into **risk segments** (one feature per span a checkpoint covers) and styled with data-driven `line-color`. The selected route is drawn thick and opaque; the others are thin and faded.
- **Moving the slider changes one paint property.** The heatmap source holds all 49 frames as properties `h0…h48`. Scrubbing calls `setPaintProperty('heatmap-weight', ['get', 'h' + hour])`, inside `requestAnimationFrame`. Data is never re-uploaded and React doesn't re-render. Truck positions are recomputed from `timeline` with a binary search and pushed with `source.setData` (3 points).
- Heatmap radius is interpolated by zoom so the field stays smooth at every zoom level. The ramp goes transparent → yellow → orange → red → purple, matching the risk legend.
- Route geometry is simplified on the server (Douglas–Peucker) for display only; sampling uses the full geometry. The heatmap payload uses one digit per hour (~30 KB gzipped for 600 points).
- The map bundle is code-split, routes render before the heatmap arrives, and loading skeletons fill the gap.
- Budgets: interaction at 60 fps while scrubbing, under 3 s to first routes on a cold cache, under 1 s on a warm cache.
  - *Phase 2 measurement:* TomTom alone takes ~5.5 s for a 1,000-mile truck route with 2 alternatives, so the cold-cache target can't be met for long trips. Weather adds 0.7 s cold and 0.01 s cached. Phase 4 will show progress while routing instead of a blank wait.

### 6.4 As built in Phase 4
- **Types from the API:** `npm run gen:api` exports `docs/openapi.yaml` from Django and generates `src/api/schema.d.ts` with openapi-typescript, so frontend and backend can't drift apart.
- **One map instance for the app's lifetime.** It is lazy-loaded in its own chunk: the initial JS dropped from 406 KB to 92 KB gzipped. Five line layers draw the routes: the unselected casing and risk lines, the selected casing and risk lines on top, and an invisible 18 px hit layer for easy clicking. Checkpoints are a circle layer and route letters a symbol layer. Endpoints are the only DOM markers.
- **Risk-coloured routes:** each checkpoint's covered miles become one line feature with its `level`. Road miles are scaled onto the simplified display geometry. A matching "risk strip" on every route card shows the same profile from origin to destination.
- **Selection** (Zustand) is tagged with its trip id, so opening another trip falls back to its recommended route without effects or resets. Clicking a table row flies the map to that checkpoint and opens its popup. Clicking a route or checkpoint on the map updates the sidebar.
- **Shareable state:** the open trip lives in the URL (`?trip=<id>`). Reloading or sharing restores the plan and pre-fills the form.
- **Autocomplete** follows the WAI-ARIA combobox pattern (arrow keys, Enter, Escape). It searches only settled input (250 ms debounce) and never for a place already chosen.
- **Ranking explanation, improved after live testing:** a Denver → Salt Lake City plan recommended B ("equal risk to C, 1 h faster"), but the reason never said why the fastest route, A, lost. Whenever the recommendation is not the fastest route, the reason now names the fastest route and its weather drawback. Example: *"Same weather risk as Route C and 1 h 1 min faster; Route A is 36 min faster but has higher average risk (0.28 vs 0.00)."*

### 6.5 Heatmap and time slider, as built in Phase 5
- **Rendering.** The API's columnar grid becomes one GeoJSON source whose points carry all 49 hourly scores (`h0…h48`). The source is built once per trip.
  - It is drawn as blurred circles coloured by **exactly the legend's risk classes**. A kernel-density heatmap would blend levels into colours that mean nothing.
  - Low is nearly transparent so hazards stand out, and unknown hours are not drawn.
  - The circle radius follows zoom with base-2 exponential interpolation, so neighbouring grid points keep overlapping at every zoom.
- **Scrubbing only changes paint expressions.** The data is never re-uploaded. The slider state lives in a `MapPanel` component, so moving it re-renders the map and slider but never the sidebar.
  - Measured over 144 frames: p95 **15.2 ms**, max 20.5 ms, within the 16.7 ms budget for 60 fps.
  - With the state at app level it was p95 32.3 ms, which is why it moved.
- **Trucks:** each route's truck is placed at departure + T by binary search on the per-vertex `elapsed_s`. Markers dim once a truck has arrived. Arrival flags on the slider merge when they would overlap ("A·B·C").
- **Playback:** play/pause, one hour per 650 ms, stops at T+48 h, and Play at the end restarts from 0. The slider is a native range input, so keyboard and screen readers work. `aria-valuetext` reads the clock time.
- **Live example (Denver → Salt Lake City):** at T+6 h Severe and No-Travel cells build around Laramie and Cheyenne, but Route A's trucks pass them earlier. That is why its checkpoints, rated at their ETAs, are only Moderate. Being able to see this distinction is the point of the time slider.

### 6.6 Hardening, as built in Phase 6
- **End-to-end tests:** Playwright runs 6 scenarios on desktop and mobile (Pixel 7), 12 runs in total. The scenarios are: empty state; plan → cards → table → popup → route switch → scrub → play; share link; provider outage with retry; validation; and "the page never scrolls". Both `/api` and the basemap are mocked from recorded responses, so runs are deterministic and offline. Every run also fails on any browser console error.
- **Accessibility:** axe scans for WCAG 2.1 AA. They found and fixed three issues:
  - The Low badge's white text was 3.41:1 on `#2e9e5b`. The Low colour is now `#1e7f46` (5.02:1) everywhere, map included.
  - The emerald badges and grey helper text were also under 4.5:1.
  - `aria-label` was used on plain spans; the map endpoint markers now have `role="img"`.
- **Resilience:**
  - An error boundary around the map shows a clear message if WebGL is unavailable, and the sidebar keeps working.
  - A last-resort boundary covers the whole app.
  - `prefers-reduced-motion` turns off map flights and heatmap fades, and skeletons animate only `motion-safe`.
- **Production settings:** clickjacking and CSRF middleware are on. When `DEBUG` is off, HTTPS redirect, HSTS (30 days), `X-Forwarded-Proto` trust and secure cookies apply automatically, with `/api/health/` exempt from the redirect. HSTS for subdomains and preload are opt-in because they are domain-wide commitments.
- **Operations:** `manage.py purge_caches [--dry-run]` deletes cache rows past their TTL.
- **CI:** GitHub Actions runs three jobs (backend, frontend, e2e) covering every check above.

### 6.7 Accessibility
Risk is never shown by color alone: there's always a text label or icon. The slider and route cards work from the keyboard, popups are reachable by focus, and color contrast meets WCAG AA.

---

## 7. Quality strategy

| Layer | Tooling | What we test |
|-------|---------|--------------|
| Domain (the 40% logic) | pytest, parametrized tables, Hypothesis | **Every threshold boundary** (24.99/25/34.99/35/…/55; rain 0.0999/0.10/0.25/0.50/1.00/1.0001; snow likewise). Load rules at 30,000 vs 30,001 and 40,000 vs 40,001. Covered miles always add up to the route length. Ranking is a strict total order. ETA interpolation. Short trips. Target **100% branch coverage** on `domain/`. |
| Application | pytest + fakes injected through ports | PlanTrip end to end with deterministic fake router and weather; the <3-routes fallback; unknown-forecast handling |
| Adapters | pytest + `respx` recorded fixtures | Parsing TomTom/Open-Meteo responses, unit conversion, batching, retries. A shared **contract test suite** runs against every `WeatherForecaster`. |
| API | DRF `APIClient` | Validation errors, problem+json, throttling, response schema matches OpenAPI |
| Frontend | Vitest + React Testing Library | Form validation, route card ordering and badges, slider → hour mapping, truck position math, formatters |
| E2E smoke | Playwright (mocked API) | Plan a trip → see 3 routes → open a checkpoint → scrub the slider |
| Static | ruff, mypy (strict on domain), import-linter; ESLint, Prettier, `tsc --noEmit` | Run in pre-commit hooks and in CI (GitHub Actions) |

No live API calls in CI. The live provider tests sit behind `pytest -m live`.

---

## 8. Milestones

All phases are complete. Each landed as a reviewed pull request with CI green.

| Phase | Deliverable | Exit criteria |
|-------|-------------|---------------|
| ✅ **P0 Foundations + API spike** | git repo, `docker compose up` (Postgres + Django + Vite), settings from env, lint/test tooling, pre-commit. Spike scripts check TomTom alternatives on long-haul pairs (e.g., Chicago→Denver) and Open-Meteo units. | Both apps boot. Spike findings recorded in `docs/adr/0001-providers.md`. |
| ✅ **P1 Domain core (TDD)** | geo, sampling, risk classifier, load rules, scoring, recommendation | 100% branch coverage on `domain/`; boundary tables pass |
| ✅ **P2 Adapters + cache** | TomTom geocoder/router, via-point fallback, Open-Meteo forecaster, `CachedForecaster` | Contract tests pass for real (fixtures) and fake adapters |
| ✅ **P3 Use cases + API** | PlanTrip, BuildHeatmap, persistence, endpoints, OpenAPI, throttling, error mapping | API tests green; full plan works from Swagger |
| ✅ **P4 Frontend core** | Form + autocomplete, map with risk-colored routes and checkpoints, route cards, recommendation reason, popups, checkpoint table | A trip can be planned end to end in the browser |
| ✅ **P5 Heatmap + slider** | Corridor heatmap, slider with play/pause, truck markers by hour | Smooth scrubbing on a ~1,000-mi trip (profiled) |
| ✅ **P6 Hardening** | Loading/error/empty states, responsive layout, a11y pass, performance profiling, Playwright smoke | Budgets in §6.3 met |
| ✅ **P7 Docs + walkthrough** | README (setup, env, architecture, assumptions), ADRs, `docs/WALKTHROUGH.md` with screenshots, demo script | Someone new can run it in under 10 minutes |

---

## 9. Risks and how we handle them
| Risk | Mitigation |
|------|-----------|
| TomTom returns fewer than 3 distinct routes | Via-point fallback and dedupe (§3.9); warn rather than invent a route |
| Provider quotas (TomTom 2,500/day; Open-Meteo 600/min, 10k/day) | Grid snapping, cross-route dedupe, DB caches, batching, DRF throttling |
| Open-Meteo's free tier doesn't allow commercial use | Fine for development and demos; a production Routecast needs a paid Open-Meteo plan (the adapter doesn't change) |
| ETA beyond the forecast horizon | Departure limited to ≤ 7 days ahead; `UNKNOWN` level plus a warning |
| Time-zone / DST bugs | UTC internally; tests across DST transitions |
| Large payloads slow down the UI | Simplified geometry, one-digit frames, gzip, heatmap loaded after routes |
| Domain rules misread | §3 is the single source of truth, each rule has tests, and you sign off on the assumptions |

---

## 10. Open questions for you
1. **D1** — OK to use **TomTom**? You'd need to create a free key at developer.tomtom.com. Or would you prefer HERE?
2. **D7** — Sampling interval: user-selectable 10/25/50, with "auto" as the default?
3. **D8** — Classify wind on **sustained** speed (recommended) or on gusts?
4. **D9** — Count No Travel inside "severe miles" and always rank No-Travel routes last?
5. **D10** — Anchor the heatmap slider to **departure time** (recommended) or to "now"?
6. **D3** — PostgreSQL OK?
7. No user accounts or authentication in v1 — agreed?
8. Geographic scope: US/Canada with imperial units only?
