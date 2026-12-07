# Routecast

[![CI](https://github.com/sfsraheem/routecast/actions/workflows/ci.yml/badge.svg)](https://github.com/sfsraheem/routecast/actions/workflows/ci.yml)

Weather-aware route recommendations for truck drivers. Enter an origin, destination,
departure time and load weight; Routecast fetches three route options, forecasts the
weather the truck will meet at each checkpoint *when it gets there*, classifies the
risk (wind, rain, snow, adjusted for load), and recommends the safest route,
breaking ties by travel time.

> Status: Phase 5 of 7 complete — every requirement in the brief is implemented: three
> risk-scored routes with checkpoints and ETAs on the map, a recommendation with its
> reasons, and a 0-48 h corridor weather heatmap with a time slider and truck positions.
> Phase 6 (hardening) adds end-to-end and accessibility tests, CI, production security
> settings and cache maintenance. Phase 7 is the walkthrough. See [docs/PLAN.md](docs/PLAN.md).

Live-API smoke tests are excluded by default; run them with `uv run pytest -m live`
(needs `TOMTOM_API_KEY` and network).

## Stack
- **Backend:** Django 5.2 LTS + Django REST Framework, PostgreSQL, Python 3.13 (`uv`)
- **Frontend:** React 19 + TypeScript + Vite, MapLibre GL, TanStack Query, Zustand, Tailwind
- **Providers:** TomTom (routing + geocoding), Open-Meteo (weather), OpenFreeMap (basemap)

## Quick start

Prerequisites: Docker, [uv](https://docs.astral.sh/uv/), Node 22+.

```bash
cp backend/.env.example backend/.env        # then set TOMTOM_API_KEY
docker compose up --build                    # db :5433, api :8000, web :5173
```

Open http://localhost:5173 (app) and http://localhost:8000/api/docs/ (API docs).

### Running natively (faster feedback)
```bash
docker compose up -d db
cd backend && uv sync && uv run python manage.py migrate && uv run python manage.py runserver
cd frontend && npm install && npm run dev
```

## API at a glance
| Endpoint | Purpose |
|----------|---------|
| `GET /api/geocode/?q=chicago` | Place autocomplete (US/Canada) |
| `POST /api/trips/` | Plan a trip: 3 routes, checkpoints with ETA-time weather, risk, ranking |
| `GET /api/trips/{id}/` | Reload a saved plan |
| `GET /api/trips/{id}/heatmap/` | 0-48 h risk heatmap along the corridor |

Errors are RFC 7807 `application/problem+json`. Full schema: `/api/schema/`, Swagger UI: `/api/docs/`.

```bash
curl -s localhost:8000/api/trips/ -H 'Content-Type: application/json' -d '{
  "origin": {"label": "Chicago, IL", "lat": 41.8781, "lng": -87.6298},
  "destination": {"label": "Denver, CO", "lat": 39.7392, "lng": -104.9903},
  "departure_at": "2026-12-08T08:00:00-06:00", "load_weight_lb": 42000}'
```

## Quality checks
```bash
# backend
cd backend
uv run pytest --cov=routecast --cov-report=term-missing
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
uv run python manage.py spectacular --validate --fail-on-warn --file /dev/null

# frontend
cd frontend
npm run lint && npm run typecheck && npm run format:check && npm run test:coverage

npm run e2e              # Playwright: desktop + mobile, axe WCAG 2.1 AA scans (mocked API)

# after changing the API: regenerate docs/openapi.yaml and the frontend's types
npm run gen:api
```

CI (`.github/workflows/ci.yml`) runs all of the above on every pull request, plus
`makemigrations --check`, OpenAPI validation and drift detection against
`docs/openapi.yaml`, Django's `check --deploy` with production settings, and a 100%
backend branch-coverage gate.

## Operating it
- **Cache maintenance:** `uv run python manage.py purge_caches [--dry-run]` deletes stale
  forecast and geocode rows. Run it daily from cron; trips are snapshots and are kept.
- **Production:** set `DJANGO_DEBUG=false`, a real `DJANGO_SECRET_KEY` and
  `DJANGO_ALLOWED_HOSTS`, and serve behind a TLS-terminating proxy that sends
  `X-Forwarded-Proto`. HTTPS redirect and HSTS switch on automatically; see
  `backend/.env.example` for overrides.

## Architecture in one paragraph
The backend is hexagonal: `routecast/domain` is pure Python (no Django, no HTTP) and
holds every rule from the brief — thresholds and load rules as data, checkpoint
sampling, ETA interpolation, mile attribution, ranking and explanations. Use cases in
`routecast/application` depend only on the Protocols in `routecast/ports.py`; adapters
for TomTom, Open-Meteo and Postgres (caches and the trip repository) implement them and are wired in
`routecast/container.py`. `import-linter` enforces these boundaries in CI. Details,
assumptions and the decision log: [docs/PLAN.md](docs/PLAN.md) and [docs/adr](docs/adr).
