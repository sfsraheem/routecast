# Deploying Routecast for free (Vercel + Neon)

The whole stack runs on free tiers:

| Piece | Host | Free tier |
|---|---|---|
| React app | Vercel project **routecast-web** (root `frontend/`) | Static build on Vercel's CDN |
| Django API | Vercel project **routecast-api** (root `backend/`) | One Python function; up to 300 s per request on Hobby (Routecast needs about 6 s) |
| Postgres | Neon, added through Vercel's Marketplace | 100 compute-hours and 1 GB a month; sleeps after 5 min idle; no card |
| Weather, basemap | Open-Meteo, OpenFreeMap | No account needed |

```text
browser ──► routecast-web.vercel.app ──/api/*──► routecast-api.vercel.app ──► Neon Postgres
                 (React, static)          rewrite        (Django function)  └─► TomTom, Open-Meteo
```

The web project forwards `/api/*` to the API project, so the browser only ever
talks to one domain: there's no CORS to configure, and share links like
`?trip=<id>` just work.

**Why two Vercel projects?** Vercel can deploy a frontend and a Django backend
in one project with *Services*, but that feature is still in beta. Two projects
use only generally available features.

---

## Before you start
- A [Vercel](https://vercel.com/signup) account. Sign in with GitHub, so Vercel can see the `routecast` repository.
- Your TomTom API key (the same one as in `backend/.env`).
- The code from `main`, with this deployment setup merged.

## 1. Create the API project
1. In Vercel, go to **Add New… → Project** and import the `routecast` repository.
2. **Project Name:** `routecast-api`.
3. **Root Directory:** click *Edit* and choose `backend`. Vercel should detect **Django** (it finds `manage.py`).
4. Leave the build and install settings at their defaults. `backend/pyproject.toml` already defines the build step (`python vercel_build.py`, which runs the migrations).
5. **Environment Variables:**

   | Name | Value |
   |---|---|
   | `TOMTOM_API_KEY` | your TomTom key |
   | `DJANGO_SECRET_KEY` | a long random string, e.g. the output of `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` |
   | `DJANGO_DEBUG` | `false` |

6. **Don't click Deploy yet.** The first build needs the database, which is step 2. If you already deployed, the build fails with *"DATABASE_URL is not set"*. That's expected; carry on.

## 2. Add the Neon database
1. Open the `routecast-api` project → **Storage** → **Create Database** → **Neon** (Serverless Postgres).
2. Accept the free plan, choose a region near the US (the routes are North American), and connect it to `routecast-api` for **all environments**.
3. Vercel adds `DATABASE_URL` (pooled; used by the app) and `DATABASE_URL_UNPOOLED` (direct; used for migrations) to the project automatically.

## 3. Deploy the API
1. Go to **Deployments → Redeploy** (or click **Deploy** if you never did).
2. The build log should end with Django's `Running migrations:` and a list of `Applying routecast.0001…` lines.
3. Check it's alive:
   - `https://routecast-api.vercel.app/api/health/` → `{"status":"ok"}`
   - `https://routecast-api.vercel.app/api/docs/` → Swagger UI

> **If the project name was taken,** Vercel gives the API a different domain, such
> as `routecast-api-abc.vercel.app`. Copy the actual domain from the project's
> **Domains** list. You'll need it in step 4.

## 4. Create the web project
1. If Vercel gave the API a different domain, edit **one line** in `frontend/vercel.json`, then commit and push:
   ```json
   "destination": "https://<your-api-domain>/api/$1"
   ```
2. **Add New… → Project**, import the same repository again.
3. **Project Name:** `routecast-web`. **Root Directory:** `frontend`. The framework should show **Vite**.
4. No environment variables are needed. Deploy.
5. Open `https://routecast-web.vercel.app`. That's the URL to share.

## 5. Smoke test
1. Plan **Chicago, IL → Denver, CO** with a 42,000 lb load. You should get three routes in roughly 5–10 s.
2. Click a checkpoint row and check the popup appears. Move the slider and check the heatmap changes.
3. Copy the URL (it now has `?trip=…`), open it in a private window, and check the same trip loads.

**Before recording a demo:** open the site and plan one trip a few minutes
beforehand. The first request after idle wakes both the Python function and Neon,
which adds a few seconds, and it also warms the weather cache.

---

## Updating
Push to `main`. Both projects redeploy. Each API deploy applies any new
migrations before it starts serving traffic.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| API build fails: *DATABASE_URL is not set* | Neon isn't connected to this environment | Step 2, connected to all environments; then redeploy |
| `400 Bad Request` from the API | The request's host isn't allowed | Any `*.vercel.app` domain is allowed automatically on Vercel (`VERCEL=1`). For a custom domain, add `DJANGO_ALLOWED_HOSTS=your.domain` |
| Web app shows *"Cannot reach the Routecast server"* or 404s on `/api/…` | `frontend/vercel.json` points at the wrong API domain | Step 4.1 |
| `/api/…/` returns the app's HTML instead of JSON | The rewrite source must match trailing slashes: Vercel's `/api/:path*` does not match `/api/health/` | Keep the regex form `"source": "/api/(.*)"` → `".../api/$1"` |
| Planning returns *"TomTom rejected the API key"* | `TOMTOM_API_KEY` is missing or wrong | Set it on **routecast-api**, then redeploy (env changes need a redeploy) |
| *"A data provider is temporarily unavailable"* mentioning Open-Meteo | Open-Meteo rate-limits by IP, and Vercel's outbound IPs are shared | Wait a minute and retry; forecasts are cached for an hour |
| Login page instead of the app on a *preview* URL | Vercel Deployment Protection covers previews | Use the production URL, or relax protection in Project Settings |

## Optional
- **Cache cleanup:** stale cache rows are never served, but the tables grow slowly. To prune them, run locally against Neon now and then:
  ```bash
  cd backend && vercel env pull .env.vercel   # needs the Vercel CLI, linked to routecast-api
  set -a && . ./.env.vercel && set +a && uv run python manage.py purge_caches
  ```
  Delete `.env.vercel` afterwards; it contains secrets and is git-ignored.
- **Custom domain:** add it to **routecast-web**. The API can stay on its `vercel.app` domain, because visitors never see it.
