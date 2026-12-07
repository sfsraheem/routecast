# ADR 0003 — Corridor heatmap: data shape and rendering

- Status: Accepted
- Code: `backend/routecast/domain/corridor.py`, `application/build_heatmap.py`,
  `frontend/src/lib/heatmap.ts`, `features/heatmap/`, `features/map/TripMap.tsx`

## Context
The brief asks for a weather heatmap along the trip corridor with a 0–48 hour forecast
slider, and grades UI, map and heatmap smoothness heavily. Two constraints conflict:
more grid points look better, but Open-Meteo counts **each location as one API call**,
and its free tier allows 600 a minute and 10,000 a day.

## Decisions

**The grid is a lattice that follows the routes, not a bounding box.** Every S miles
along each route, points are dropped across it out to ±30 mi and snapped to an
S-degree grid, so overlapping routes share points. S grows from 0.1° until the lattice
fits `HEATMAP_MAX_POINTS`. The default of 300 keeps a long trip plus its checkpoints
near 370 calls on a cold cache. Chicago → Denver gets about 31-mile spacing; a paid
plan with `HEATMAP_MAX_POINTS=1000` gets about 17 miles.

**Hour levels are classified on the server and shipped once.** The backend classifies
every point for every hour, using the same `RiskClassifier`, reading rule and load
weight as the checkpoints. The response is columnar and has one character per hour
(`"0012334-…"`). A 300-point heatmap is about 16 KB, or 1 KB gzipped, and is stored
with the trip as an immutable snapshot.

**Blurred circles in the legend's colours, not a density heatmap.** A kernel-density
heatmap adds neighbouring weights, so the colours would mean density, not risk, and
two Moderate cells could look Severe. Each point is instead a blurred circle coloured
by exactly its risk class. Low is nearly transparent so hazards stand out, and unknown
hours are not drawn. The radius uses base-2 exponential zoom interpolation, matching
MapLibre's own scaling, so neighbouring points overlap at every zoom.

**Moving the slider changes only paint expressions.** All 49 hourly scores sit on each
feature (`h0…h48`). Moving the slider swaps `['get', 'hN']` in `circle-color` and
`circle-opacity`; no data is re-uploaded. The slider state lives in a `MapPanel`
component, so the sidebar never re-renders while scrubbing. Measured over 144 frames
stepping through all 49 hours, frame time was p95 15.2 ms and at most 20.5 ms, within
the 16.7 ms budget for 60 fps. With the slider state at app level it had been p95
32.3 ms.

**Truck positions come from the route's own timing.** Each route ships `elapsed_s` per
vertex of its simplified geometry. The truck sits at departure + T, found by binary
search, so its position agrees with the checkpoint ETAs.

## Consequences
- The heatmap and checkpoints can never disagree about the risk of the same place and
  hour, because they share one classifier and one reading rule.
- Resolution is a configuration choice traded against API cost, not a code change.
- The snapshot semantics mean an old trip shows the forecast as it was when planned. That's
  intentional for a plan, and re-planning gives fresh weather.
