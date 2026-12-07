# Routecast

[![CI](https://github.com/sfsraheem/routecast/actions/workflows/ci.yml/badge.svg)](https://github.com/sfsraheem/routecast/actions/workflows/ci.yml)

**Weather-aware route planning for truck drivers.** Enter where you're going, when you
leave and how heavy your load is. Routecast compares three truck routes, forecasts the
weather **for the hour the truck will actually reach each checkpoint**, rates the risk
using the wind, rain, snow and load-weight rules, and recommends the safest route,
explaining why in plain English.

![Routecast: three routes coloured by risk; the recommended Route B avoids a storm building over Wyoming](docs/images/heatmap.jpg)

*Denver → Salt Lake City with a 44,000 lb load. Six hours after departure, Severe and
No-Travel cells (red and purple) build over Laramie and Cheyenne on Route A's corridor.
Routecast recommends Route B and says why: "Route A is 36 min faster but has higher
average risk (0.28 vs 0.00)."*

**→ [Guided walkthrough and 5-minute demo script](docs/WALKTHROUGH.md)** ·
**[Deploy it free on Vercel + Neon](docs/DEPLOY.md)**

---

## What it does

| Requirement from the brief | Where to see it |
|---|---|
| Origin, destination, departure date/time, load weight | Trip form with place autocomplete (US/Canada) |
| 3 route options from a routing API | TomTom truck routing (weight-aware) + a via-point fallback when it returns fewer |
| Weather sampled every 10 / 25 / 50 mi at the truck's ETA | Checkpoint spacing selector (Auto picks from trip length) |
| Risk from the thresholds and load rules | Every checkpoint shows wind/rain/snow, the level of each, and which load rule fired |
| Recommend the best route (severe → high → average risk → time) | Ranked route cards, each with a generated reason |
| Routes, checkpoints, risk, ETAs and summaries on a map | Risk-coloured routes, clickable checkpoints, checkpoint table |
| Weather heatmap along the corridor with a 0–48 h slider | Heatmap in the legend's colours, play/pause, truck positions at each hour |

<table><tr>
<td width="62%"><img src="docs/images/checkpoint.jpg" alt="A checkpoint popup on Route A: mile 100, 32 mph wind with 49 mph gusts, rated Moderate, driven by wind"></td>
<td width="38%"><img src="docs/images/mobile.jpg" alt="The same trip on a phone: map with heatmap and slider above the trip form"></td>
</tr><tr>
<td><em>Every rating explains itself: ETA, weather, the level for each hazard, and which hazard drove it.</em></td>
<td><em>Responsive: on phones, only the panel scrolls.</em></td>
</tr></table>

## Quick start

Prerequisites: Docker and a free [TomTom API key](https://developer.tomtom.com) (no card
needed). Weather and map tiles need no key.

```bash
cp backend/.env.example backend/.env     # set TOMTOM_API_KEY=...
docker compose up --build                # Postgres :5433, API :8000, web :5173
```

Open **http://localhost:5173** and plan a trip. API docs (Swagger UI) are at
http://localhost:8000/api/docs/.

<details>
<summary>Running natively for faster feedback (uv + Node 22)</summary>

```bash
docker compose up -d db
cd backend && uv sync && uv run python manage.py migrate && uv run python manage.py runserver
cd frontend && npm install && npm run dev
```
</details>

## How the risk rules were interpreted

The brief's tables leave a few edges open. Each one has a single explicit answer in code
([`domain/risk/`](backend/routecast/domain/risk)), and every boundary has a test.

| Question | Decision |
|---|---|
| Does 34.6 mph fall between "25–34" and "35–44"? | Bands are half-open: wind `[25, 35)` is Moderate, so there are no gaps. |
| Rain 0.25 in/hr is in both "0.10–0.25" and "0.25–0.50" | A shared boundary goes to the **higher** band, which is the safer reading. |
| Rain exactly 1.00 in/hr, snow exactly 3.0 in/hr | The brief says No Travel is "**over**" those, so both are Severe. |
| Load exactly 30,000 / 40,000 lb | The load rules say "**>**", so these don't trigger. |
| Sustained wind or gusts? | Sustained wind is classified; gusts are shown for context. |
| Where do No-Travel miles go in the ranking? | They count as severe miles, and any route with No-Travel miles ranks below every route without. |
| How many miles does a checkpoint represent? | Half the distance to each neighbouring checkpoint, so they add up to the route length. |
| Which forecast hour applies at an ETA? | Rain and snow use the hour containing the ETA; wind uses the nearest hour. |
| Float noise (0.01 + 0.09 = 0.0999…) | Values are rounded before comparison, so they can't drop a band. |

The full rule set, worked through: [docs/PLAN.md §3](docs/PLAN.md#3-domain-rules--the-brief-turned-into-exact-rules).
The decisions: [ADR 0002](docs/adr/0002-risk-rules.md).

## Architecture

```mermaid
flowchart LR
  UI["React + MapLibre<br/>form, route cards, map, slider"] -->|JSON| API["DRF API<br/>validation, problem+json"]
  API --> UC["Use cases<br/>PlanTrip, BuildHeatmap"]
  UC --> D["Domain, pure Python<br/>sampling, risk, scoring, ranking"]
  UC --> P{{"Ports: Python Protocols"}}
  A["Adapters<br/>TomTom, Open-Meteo, caches, repository"] -.->|implement| P
  A --> TT[(TomTom)]
  A --> OM[(Open-Meteo)]
  A --> PG[(PostgreSQL)]
```

- **Hexagonal backend.** Every rule from the brief lives in `routecast/domain`, which is pure Python with no Django or HTTP. Use cases depend only on Protocols (`ports.py`). Adapters for TomTom, Open-Meteo and Postgres are wired in one composition root (`container.py`). `import-linter` enforces these boundaries in CI.
- **One weather call per trip.** Checkpoints from all routes are snapped to a 0.1° grid, deduplicated, fetched in parallel batches, and cached in Postgres for an hour.
- **A smooth slider by design.** The heatmap's 49 hourly frames ship once. Moving the slider changes only a MapLibre paint expression; no data is re-uploaded and the sidebar never re-renders. Measured p95 frame time is 15.2 ms, within the 60 fps budget.
- **Trips are shareable snapshots** (`?trip=<id>`), stored as queryable route rows plus compact encoded geometry.

More detail: [docs/PLAN.md](docs/PLAN.md) (design and decision log),
[docs/adr/](docs/adr) (provider choice, risk rules, heatmap rendering).

## Quality

| | |
|---|---|
| Backend | 290 tests, **100% branch coverage** (enforced in CI), mypy `--strict`, ruff, architecture contracts |
| Frontend | 71 unit/component tests (Vitest + Testing Library), strict TypeScript, ESLint, Prettier |
| End-to-end | Playwright: 6 scenarios × desktop and mobile, run against recorded API responses |
| Accessibility | axe WCAG 2.1 AA scans in the e2e suite; keyboard-operable autocomplete, table and slider; risk never shown by colour alone |
| Production | `check --deploy` clean: HTTPS redirect, HSTS, secure cookies, CSRF and clickjacking protection |
| CI | GitHub Actions runs all of the above on every pull request, plus migration and OpenAPI-drift checks |

<details>
<summary>Running the checks locally</summary>

```bash
cd backend
uv run pytest --cov=routecast            # add -m live to hit the real providers
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports

cd frontend
npm run lint && npm run typecheck && npm run format:check && npm run test:coverage
npm run e2e                              # first time: npx playwright install chromium
npm run gen:api                          # after API changes: regenerate OpenAPI + TS types
```
</details>

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/geocode/?q=chicago` | Place autocomplete (US/Canada, cached 30 days) |
| `POST /api/trips/` | Plan a trip: 3 ranked routes, checkpoints with ETA-time weather and risk |
| `GET /api/trips/{id}/` | Reload a saved trip |
| `GET /api/trips/{id}/heatmap/` | 0–48 h risk grid along the corridor |

Errors are [RFC 7807](https://www.rfc-editor.org/rfc/rfc7807) `application/problem+json`.
The full schema is in [`docs/openapi.yaml`](docs/openapi.yaml); CI fails if it drifts
from the code.

```bash
curl -s localhost:8000/api/trips/ -H 'Content-Type: application/json' -d '{
  "origin": {"label": "Chicago, IL", "lat": 41.8781, "lng": -87.6298},
  "destination": {"label": "Denver, CO", "lat": 39.7392, "lng": -104.9903},
  "departure_at": "2026-12-08T08:00:00-06:00", "load_weight_lb": 42000}'
```

## Operating it

- **Providers and quotas:** TomTom's free tier allows 2,500 requests a day. Open-Meteo's free tier is 10,000 location-calls a day and **non-commercial**; a production deployment needs its paid plan. The heatmap's point budget (`HEATMAP_MAX_POINTS`, default 300) is sized to the free tier ([ADR 0001](docs/adr/0001-providers.md)).
- **Cache maintenance:** run `manage.py purge_caches [--dry-run]` daily.
- **Hosting:** [docs/DEPLOY.md](docs/DEPLOY.md) deploys the React app and the Django API as two free Vercel projects with Neon Postgres. Migrations run on every deploy, and Vercel's hostnames are allowed automatically.
- **Production elsewhere:** set `DJANGO_DEBUG=false`, a real `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`, and serve behind a TLS-terminating proxy. The HTTPS redirect and HSTS switch on automatically; see `backend/.env.example`.

## Known limitations

- ETAs use TomTom's traffic-aware driving times and don't add hours-of-service rest breaks, so on multi-day trips the truck is assumed to drive continuously.
- Only wind, rain and snow are rated (as in the brief). Ice, fog and temperature are not.
- Forecasts reach about 14 days ahead, so departures are limited to the next 7 days. Checkpoints beyond the forecast horizon are marked Unknown and excluded from scores, with a warning.
- Long-haul planning takes about 6 s, almost all of it TomTom computing truck alternatives. The UI shows progress while it works.
