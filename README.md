# Routecast

Weather-aware route recommendations for truck drivers. Enter an origin, destination,
departure time and load weight; Routecast fetches three route options, forecasts the
weather the truck will meet at each checkpoint *when it gets there*, classifies the
risk (wind, rain, snow, adjusted for load), and recommends the safest route,
breaking ties by travel time.

> Status: Phase 2 of 7 complete — domain core plus provider adapters (TomTom routing and
> geocoding, Open-Meteo weather, Postgres caches). See [docs/PLAN.md](docs/PLAN.md).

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

## Quality checks
```bash
# backend
cd backend
uv run pytest --cov=routecast.domain --cov-report=term-missing
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports

# frontend
cd frontend
npm run lint && npm run typecheck && npm run format:check && npm test
```

## Architecture in one paragraph
The backend is hexagonal: `routecast/domain` is pure Python (no Django, no HTTP) and
holds every rule from the brief — thresholds and load rules as data, checkpoint
sampling, ETA interpolation, mile attribution, ranking and explanations. Use cases in
`routecast/application` depend only on the Protocols in `routecast/ports.py`; adapters
for TomTom, Open-Meteo and the Postgres cache implement them and are wired in
`routecast/container.py`. `import-linter` enforces these boundaries in CI. Details,
assumptions and the decision log: [docs/PLAN.md](docs/PLAN.md) and [docs/adr](docs/adr).
