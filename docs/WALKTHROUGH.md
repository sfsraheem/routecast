# Routecast walkthrough

Three ways in, depending on your time:

1. **[A 5-minute demo script](#1-five-minute-demo-script)**: what to click and say, for a live demo or screen recording.
2. **[A tour of the product](#2-product-tour)**: each screen and what it tells a driver.
3. **[A tour of the code](#3-code-tour)**: the files to read, in order, to verify the logic.

Setup is in the [README](../README.md#quick-start): `docker compose up --build`, then open
http://localhost:5173.

---

## 1. Five-minute demo script

Weather changes, so pick a corridor with something interesting in the forecast. In
winter, I-80 through Wyoming (Denver → Salt Lake City) often has wind, and
Chicago → Denver is a good calm baseline. The quotes below are from a real run on
Dec 7, 2026 (see the screenshots in the README).

| Time | Do | Say |
|---|---|---|
| 0:00 | Open the app with the empty state showing. | "Routecast picks the safest truck route by checking the weather **for the hour the truck reaches each point**, not the weather now." Point at the three rules in the panel. |
| 0:30 | Type `Denv`, choose **Denver, CO** with the keyboard; type `Salt`, choose **Salt Lake City, UT**. Set the load to **44000**. Leave spacing on **Auto**. | "Places come from TomTom's search, restricted to the US and Canada. Load weight matters: over 30,000 lb, 45 mph wind becomes No Travel." |
| 1:00 | Click **Find safest route**. | "TomTom computes three *truck* routes for this weight. That's most of the ~6 seconds. Then one batched weather lookup covers every checkpoint on all three routes." |
| 1:20 | Results appear. Point at the cards. | "B is recommended. The reason says why, *including why not the fastest*: 'Route A is 36 min faster but has higher average risk.' The strip on each card is the route's risk from start to finish." |
| 2:00 | Select **Route A**. Click the first **Moderate** row in the table. | "The map flies to that checkpoint: at the truck's ETA, 32 mph wind gusting to 49. Moderate, driven by wind. Every rating shows its inputs and which hazard set it." |
| 2:45 | Drag the slider to **T+6 h**. | "This is the corridor forecast for six hours after departure, in the same risk colours. Severe and No-Travel cells are building over Laramie and Cheyenne. The amber markers are where each truck would be right now." |
| 3:30 | Press **Play**, then pause. | "Hour by hour. Route A's truck crosses Wyoming *before* the worst of it, which is why its checkpoints are Moderate, not Severe. That's the point of rating each checkpoint at its ETA." |
| 4:00 | Copy the URL and open it in a new tab. | "Every plan is a shareable snapshot: same routes, same forecast, form pre-filled." |
| 4:20 | Open http://localhost:8000/api/docs/. | "A documented REST API: errors are `problem+json`, and the TypeScript types are generated from this schema." |
| 4:40 | Show the CI badge or the README Quality table. | "290 backend tests at 100% branch coverage, 71 frontend tests, Playwright with accessibility scans on desktop and mobile, all in CI." |

**If the weather is calm everywhere,** all checkpoints are Low and the fastest route
wins. Say so: "the rules fall through to travel time". Then show the load rule on a
windy day, or point to the boundary tests in `tests/domain/test_classifier.py`.

---

## 2. Product tour

### Planning
![Overview](images/overview.jpg)

- **The form** validates in the browser with the same rules as the API: a departure within 7 days, a load of 1–80,000 lb, and places chosen from the list. API errors appear next to the field they belong to.
- **Checkpoint spacing.** Auto uses 10 mi up to 300 mi trips, 25 mi up to 1,000 mi, and 50 mi beyond. All three routes use the same spacing so their numbers are comparable.
- **Route cards** are ranked best-first. Each shows time, distance, arrival, No-Travel, Severe+ and High miles, average risk (0–4), the worst level met, and the reason for its rank.

### Inspecting risk
![Checkpoint details](images/checkpoint.jpg)

- **On the map,** the selected route is bold and on top. Each stretch is coloured by the checkpoint that covers it. Clicking a route, its letter badge or a checkpoint selects it.
- **The checkpoint popup** shows the ETA, wind (with gusts), rain and snow; the level of each hazard after load rules; which hazards drove the rating; any load rule that applied; and the miles it covers.
- **The table** lists every checkpoint on the selected route. Clicking a row flies the map to it.

### Looking ahead
![Heatmap at T+6 h](images/heatmap.jpg)

- **Heatmap:** risk around all three routes for each hour from departure to T+48 h, in the legend's colours. Low is nearly invisible so hazards stand out.
- **Slider:** drag, use the arrow keys, or press play. The summary counts hazard areas at that hour, and the flags show when each route arrives.
- **Trucks:** amber markers show where each route's truck is at the selected hour, and dim after arrival.

### On a phone
<img src="images/mobile.jpg" alt="Mobile layout" width="320">

The map stays at the top and only the panel scrolls. The slider compacts, and every
control is reachable by touch and keyboard.

---

## 3. Code tour

Read these in order; each is short.

1. **The rules as data:** [`domain/risk/thresholds.py`](../backend/routecast/domain/risk/thresholds.py) and [`load_rules.py`](../backend/routecast/domain/risk/load_rules.py). The brief's tables, line for line.
2. **Classification:** [`domain/risk/classifier.py`](../backend/routecast/domain/risk/classifier.py). Worst hazard wins; drivers and load rule are recorded. Boundary tests: [`tests/domain/test_thresholds.py`](../backend/routecast/tests/domain/test_thresholds.py), [`test_classifier.py`](../backend/routecast/tests/domain/test_classifier.py).
3. **When the truck gets there:** [`domain/sampling.py`](../backend/routecast/domain/sampling.py) (checkpoints, ETAs, mile coverage) and [`domain/forecast.py`](../backend/routecast/domain/forecast.py) (which forecast hour applies).
4. **Scoring and ranking:** [`domain/scoring.py`](../backend/routecast/domain/scoring.py) and [`domain/recommendation.py`](../backend/routecast/domain/recommendation.py). The ranking key, plus the generated reasons and warnings.
5. **The use case:** [`application/plan_trip.py`](../backend/routecast/application/plan_trip.py). Routes, then one forecast fetch, then classify, score and rank, then save. It depends only on [`ports.py`](../backend/routecast/ports.py).
6. **Providers:** [`adapters/tomtom/`](../backend/routecast/adapters/tomtom), [`adapters/open_meteo/`](../backend/routecast/adapters/open_meteo) and [`adapters/alternatives.py`](../backend/routecast/adapters/alternatives.py) (the fallback for fewer than 3 routes). Wired together in [`container.py`](../backend/routecast/container.py).
7. **The map:** [`frontend/src/features/map/TripMap.tsx`](../frontend/src/features/map/TripMap.tsx) with [`lib/geo.ts`](../frontend/src/lib/geo.ts) (risk segments, truck positions) and [`lib/heatmap.ts`](../frontend/src/lib/heatmap.ts) (paint expressions).

Verify the rules yourself:

```bash
cd backend && uv run pytest routecast/tests/domain -v   # every threshold and load-rule boundary
```

Design background: [PLAN.md](PLAN.md) (§3 is the full rule set) and the
[ADRs](adr/): provider choice, risk-rule interpretation, heatmap rendering.
