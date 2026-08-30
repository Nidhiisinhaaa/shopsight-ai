# Architecture

## Request flow

```
HTTP request
   │
   ▼
view  (analytics/views.py, ml/views.py, analytics/api.py, ml/api.py)
   │   – parses/validates query params (FilterParamsSerializer)
   │   – checks auth (@login_required / IsAuthenticated)
   │   – calls one or more service functions
   ▼
service  (analytics/services/*.py, ml/*.py)
   │   – pure function: fn(start, end, state=None, category=None) -> dict
   │   – all aggregation lives here (ORM annotate/aggregate, a little pandas)
   │   – 5-minute locmem cache keyed by every argument
   ▼
ORM  (orders/, catalog/ models)
   │
   ▼
SQLite
```

The dashboard pages render an almost-empty HTML shell. Every chart then fetches
its data from `/api/v1/` in the browser, so the page views only need the filter
options and (for the Overview) the server-rendered manifest strip. The API
endpoints are thin: validate params, call the matching service function, wrap
the result in `{"filters": ..., "data": ...}`.

## Why analytics logic is not in views

**Testability.** A service function takes plain arguments and returns a plain
dict. `analytics/tests/test_services.py` calls them directly with dates — no
request, no client, no HTTP. The exact-value assertions (revenue, on-time rate)
would be far more awkward to write against a view.

**One implementation, many surfaces.** The same `kpi_summary()` backs the JSON
API, the CSV export, and the PDF report. If aggregation lived in a view it would
have to be duplicated or the other surfaces would have to call the view.

**Caching in one place.** The `@cached` decorator wraps every service function
with a locmem cache keyed by its arguments. Views don't think about caching.

**A hard rule, enforced.** `CLAUDE.md` states: *"Analytics logic lives in
`services/`, never in views. Views only call services."* and *"Views never touch
the ORM for analytics and never contain aggregation logic."* Keeping to it means
a reviewer can find every aggregation by looking in one directory.

## Service conventions

- Signature: `fn(start: date, end: date, state: str | None = None, category:
  str | None = None) -> dict`. Some take extra keyword args (`seller_leaderboard`
  adds `sort`/`page`, `manifest_strip` adds `days`).
- Return JSON-ready primitives only: `float`/`int`/`str`/`list`/`dict`. Money is
  rounded to 2 dp, durations converted to days.
- Never raise on an empty queryset — return zeros / empty lists.
- `base_orders()` in `services/_common.py` applies the shared filters and
  excludes `canceled` / `unavailable`; everything builds on it.
- Prefer ORM aggregation. pandas is used only for the RFM quintiles and the
  cohort pivot.

## ML layer

`ml/` mirrors the pattern: `train()` functions build a frame from the ORM, fit a
scikit-learn model, and persist it with joblib to `ml/artifacts/` (gitignored).
`predict_*()` functions load the artifact and return a dict, raising
`ModelsNotTrained` if it is missing — the API maps that to HTTP 503. Every
`train_models` run records a `PredictionRun` row (metrics, row count, path).

## Settings

`shopsight/settings/` is split into `base` / `dev` / `prod`. `manage.py`
defaults to `dev`; `wsgi.py` / `asgi.py` default to `prod`. `prod` reads
secrets and host config from the environment via `python-decouple`.
