# ShopSight AI

An e-commerce analytics dashboard. It ingests marketplace order data and
surfaces revenue trends, delivery performance, customer segmentation, seller
performance, review sentiment, and three machine-learning models (revenue
forecast, customer segments, delivery-delay risk).

Built with Django 5, Django REST Framework, Django templates + vanilla JS +
Chart.js, scikit-learn, and SQLite. No Docker, no Node build step, no external
services — it runs on a fresh machine with the commands below.

### Highlights

- **6 dashboard pages** in a custom "Freight Manifest" design system, with a
  sticky filter bar (date range / state / category) that refetches every chart
  without a page reload.
- **All aggregation in a testable service layer** (`analytics/services/`) —
  views never touch the ORM. See `DOCS/ARCHITECTURE.md`.
- **A documented REST API** at `/api/v1/` (browsable at `/api/docs/`), with
  `?format=csv` on every endpoint.
- **3 scikit-learn models** — revenue forecast, KMeans segments, delivery-delay
  classifier — trained by one command and served over `/api/v1/ml/`.
- **Server-side PDF report** (reportlab + matplotlib, no browser needed).
- **Login-gated**, with a one-command demo user. No sign-up flow.
- **92 tests, 96% coverage** on the service / API / ML code; CI config included.

---

## The pages

| Page | URL | What it shows |
|------|-----|---------------|
| Overview | `/` | Revenue / orders / AOV / on-time KPIs with a per-day "manifest strip", revenue time series, revenue by category |
| Delivery | `/delivery/` | Delivery-time histogram, estimate-accuracy bar, per-state on-time table |
| Customers | `/customers/` | RFM segments, monthly cohort-retention heatmap |
| Sellers | `/sellers/` | Sortable, paginated seller leaderboard with a detail drawer |
| Reviews | `/reviews/` | The delay-vs-review-score finding, score distribution |
| Insights | `/insights/` | 30-day revenue forecast, KMeans segments, live delivery-delay risk scorer |

The app opens on a sign-in screen (see `create_demo_user` below).

### Screenshots

Drop PNGs into a `screenshots/` folder and these will render:

| | |
|---|---|
| ![Overview](screenshots/overview.png) | ![Delivery](screenshots/delivery.png) |
| ![Customers](screenshots/customers.png) | ![Sellers](screenshots/sellers.png) |
| ![Reviews](screenshots/reviews.png) | ![Insights](screenshots/insights.png) |

---

## Requirements

- **Python 3.10 or newer** (3.11+ recommended). Check with `python --version`.
- Nothing else. Every dependency is pure-pip and installs on Windows without a
  compiler.

---

## Setup

### Windows (PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py train_models
python manage.py create_demo_user
python manage.py runserver
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py train_models
python manage.py create_demo_user
python manage.py runserver
```

Then open <http://127.0.0.1:8000/> and sign in with **`demo` / `demo1234`**.

- `seed_demo` generates 25,000 synthetic orders (18 months, deterministic with
  `--seed 42`). No licensed data is bundled.
- `train_models` fits the three ML models used by `/insights/`. The page works
  without it, but the ML panels show a "not trained" message until you run it.
- `create_demo_user` creates/reset the login `demo` / `demo1234`. There is no
  sign-up flow — this is an internal tool. For the Django admin
  (`/admin/`, site name "Data") run `python manage.py createsuperuser`.

---

## Using the real Olist dataset (optional)

The demo runs entirely on synthetic data. To use the real
[Olist Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
CSVs:

1. Download the 9 CSVs from Kaggle (the license is non-commercial, so they are
   **not** included here).
2. Put them in `data/olist/` (keep the original filenames).
3. Load them:

   ```bash
   python manage.py load_olist --path data/olist/ --flush
   python manage.py train_models
   ```

`load_olist` skips rows with a missing foreign key, de-duplicates, localizes
timestamps to `America/Sao_Paulo`, and prints a per-file summary. Re-running is
idempotent; `--flush` clears the tables first.

---

## Exports

- Every chart has a **Download CSV** control — it hits
  `/api/v1/<endpoint>/?format=csv` with the current filters applied.
- The Overview page has an **Export report (PDF)** button
  (`/reports/overview.pdf`) — KPIs, a revenue chart, and the headline finding,
  rendered server-side with reportlab + matplotlib.
- The full API is browsable at `/api/docs/` (OpenAPI schema at `/api/schema/`).

---

## Project structure

```
shopsight/        Django project: settings (base/dev/prod), root urls, wsgi/asgi
core/             Base template + shell, login page, error pages, admin branding,
                  create_demo_user, the "manifest strip" is defined in analytics
catalog/          Product and Seller models (mirror the Olist schema)
orders/           Customer, Order, OrderItem, Payment, Review models;
                  load_olist + seed_demo management commands
analytics/        services/ (all aggregation logic), the /api/v1/ endpoints,
                  the dashboard page views, CSV renderer, PDF report
ml/               forecast / segmentation / delay models, train_models command,
                  /api/v1/ml/ endpoints, the /insights/ page
```

Request flow: **view → service (`analytics/services/`) → ORM**. Views never run
aggregation. See `DOCS/ARCHITECTURE.md`.

---

## Running the tests

```bash
pytest
```

92 tests. `pytest-django` with a session-scoped fixture that seeds 2,000 orders
once, and a smoke test that logs in as the demo user and walks every URL.
Coverage on `services/`, the API, and `ml/` is printed at the end (**96%**; an
80% floor is enforced). `python manage.py test` also runs the non-pytest subset
(91 tests). `.github/workflows/ci.yml` runs migrations, a `--deploy` check, and
`pytest` on every push.

---

## Common errors

| Symptom | Cause & fix |
|---------|-------------|
| `SyntaxError` on install, or `django` won't import | **Wrong Python version.** Needs 3.10+. `python --version`; recreate the venv with a newer interpreter. |
| `no such table: orders_order` / `OperationalError` | **Migrations not applied.** Run `python manage.py migrate`. |
| Dashboard loads but every chart says "No orders in this range" | **`seed_demo` was not run** (or the date filter is outside the data). Run `python manage.py seed_demo`, then widen the date range. |
| `/insights/` panels show "Models not trained. Run: python manage.py train_models" (HTTP 503) | The ML artifacts are missing. Run `python manage.py train_models`. |
| Login page loops / "CSRF verification failed" | You are hitting the site over a host not in `ALLOWED_HOSTS` (prod) — set it in `.env`. In dev, use `127.0.0.1:8000`. |
| Login does nothing, or a page looks out of date | A stale `runserver` is still bound to port 8000. Stop it (`Ctrl+C`), or on Windows `taskkill /F /IM python.exe /T`, then start one fresh server in its own terminal. |
| `/static/` 404 in production | Run `python manage.py collectstatic`. WhiteNoise serves the collected files; Nginx is optional. |
| `pytest` fails with "coverage below 80%" but tests pass | You ran `pytest --co` (collect-only) or a single test file. Run plain `pytest` for the real number. |

---

## Deployment

See `deploy/` for a gunicorn config, a systemd unit, and an Nginx server block
(all with placeholder paths). Static files are handled by WhiteNoise, so the app
serves `/static/` itself after `collectstatic` — Nginx is only an optimization.
`shopsight.settings.prod` reads `SECRET_KEY`, `ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS`, and the SSL/HSTS toggles from the environment.
