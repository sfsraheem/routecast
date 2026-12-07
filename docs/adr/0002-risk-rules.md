# ADR 0002 — How the brief's risk rules are interpreted

- Status: Accepted
- Code: `backend/routecast/domain/risk/`, `sampling.py`, `forecast.py`, `scoring.py`, `recommendation.py`
- Tests: `backend/routecast/tests/domain/` (100% branch coverage)

## Context
The brief gives threshold tables for wind, rain and snow, three load rules and a
four-step ranking. As written, the tables leave a few edges open: gaps between integer
ranges, overlapping boundaries, and "over" versus "or more". A safety tool cannot
leave those to chance, so each one needs a single answer.

## Decisions

**Bands are contiguous, half-open intervals, stored as data.** Each hazard is a
`HazardScale` holding a list of lower bounds; a value gets the highest band whose bound
it meets.
- Wind `[25, 35)` is Moderate, so 34.6 mph is Moderate rather than falling between bands.
- A shared boundary (rain 0.25 and 0.50, snow 1.0 and 2.0) goes to the **higher** band.
  Where the brief is ambiguous, the safer reading wins.
- Rain and snow No Travel are "over" 1.00 and 3.0, so those exact values are Severe.
  Wind No Travel is "55 or more", so 55 is No Travel.
- Values are rounded (wind to 2 decimals, precipitation to 3) before comparison, so
  float sums such as rain + showers = 0.0999… cannot drop a band.

**Load rules only raise the wind level.** Each rule matches a wind band and a load
"strictly over" a limit, so 30,000 lb and 40,000 lb exactly do not trigger. A
checkpoint records a rule only when it actually raised the level, and the UI shows the
rule's description.

**The checkpoint level is the worst hazard.** The hazards at that level are recorded as
"drivers", so every rating can explain itself.

**Sustained wind is classified; gusts are displayed.** The thresholds match sustained
speeds (55 mph sustained is extreme), whereas gusts reach 55 mph in ordinary storms.

**Weather is read at the ETA.** ETAs come from the provider's per-vertex travel
times, not a constant speed.
- Precipitation uses the hourly total for the hour *containing* the ETA.
- Wind, an instantaneous value, uses the nearest hour.
- An ETA beyond the forecast gives `UNKNOWN`. Those miles are excluded from averages,
  and a warning is shown.

**Miles are attributed by halfway points.** A checkpoint covers the road halfway to each
neighbour, so coverage adds up to the route length.
- "Severe miles" means Severe **or worse**.
- Average risk is weighted by distance over the known miles (Low 0 … No Travel 4).

**Ranking is lexicographic, with No Travel first.** The sort key is
`(has No-Travel miles, severe miles, high miles, average risk, duration)`. Miles are
rounded to 0.1 and the average to 0.01, so noise cannot decide a ranking. Full ties
keep the provider's order.

**Every recommendation explains itself.** The reason names the deciding criterion
against the runner-up. If the recommended route is not the fastest, it also names the
fastest route and its weather drawback. This last part came from live testing: a
Denver → Salt Lake City plan was recommended with no mention of why the faster route lost.

## Consequences
- Each decision is a parametrised boundary test, so a change of interpretation
  is a one-line edit to a data table plus an updated test.
- A different reading (for example, classifying on gusts) is a configuration change
  to `RiskClassifier`, not a rewrite.
