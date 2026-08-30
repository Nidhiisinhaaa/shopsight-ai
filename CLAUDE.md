# CLAUDE.md — ShopSight AI

Every session reads this file first. Follow it exactly.

## PROJECT

ShopSight AI — an e-commerce analytics dashboard. It ingests marketplace order
data and surfaces revenue trends, delivery performance, customer segmentation,
seller performance and review sentiment. Sold as a ready-to-run final year
project, so it must run on a fresh machine with: `pip install -r
requirements.txt`, `python manage.py migrate`, `python manage.py seed_demo`,
`python manage.py runserver`.

## HARD RULES

- SQLite3 only. No Postgres, no Docker, no Redis, no Celery.
- No TypeScript. No React. Django templates + vanilla JS + Chart.js via CDN.
- Every dependency must be pure-pip installable on Windows without build tools.
- No secrets in code. Use python-decouple with a `.env.example` committed.
- Never write a migration by hand; always use `makemigrations`.
- Analytics logic lives in `services/`, never in views. Views only call services.
- Every service function must be independently testable with no request object.

## DESIGN SYSTEM — "Freight Manifest"

The visual language comes from shipping manifests and courier tracking, not from
generic SaaS dashboards. Do not use gradients, glassmorphism, or purple/blue
startup palettes.

Colors (defined once as CSS custom properties in `static/css/tokens.css`):

```
--mist:    #F2F4F3   page canvas
--ink:     #16232B   primary text, chart axes, table rules
--teal:    #0E7C7B   primary accent, on-time / positive states
--signal:  #FF6B2C   alerts, delayed shipments, negative deltas
--dock:    #C9D2D0   borders, hairlines, disabled states
--paper:   #FFFFFF   card surfaces
```

Type (Google Fonts):

- Display / KPI numbers: IBM Plex Sans Condensed, weight 600, tight tracking
- Body / UI: IBM Plex Sans, weights 400 and 500
- Data, IDs, tables: IBM Plex Mono, weight 400, tabular numerals on

Rules:

- All numeric columns and KPI values use IBM Plex Mono or Plex Sans Condensed
  with `font-variant-numeric: tabular-nums`. Numbers must align vertically.
- Cards are flat: 1px `--dock` border, 2px radius, no box-shadow.
- Only `--signal` and `--teal` carry meaning. Never use them decoratively.
- Section headers use an uppercase mono eyebrow label above the title.
- No dark mode. Do not add chart types that were not asked for.

## SIGNATURE ELEMENT

Every KPI card carries a "manifest strip" underneath the number: a row of thin
vertical rules, one per day for the last 30 days, height scaled to that day's
order volume, colored `--teal` when that day's on-time delivery rate was above
the period average and `--signal` when below. It is a real data encoding, not a
sparkline decoration. Build it as a reusable template tag that renders inline
SVG — no JS charting library for this element.

## ARCHITECTURE

- Apps: `core` (base templates, tokens, home), `catalog` (products/sellers),
  `orders` (orders, items, payments, reviews, customers), `analytics`
  (services, API, dashboard views), `ml` (models and predictions).
- Request flow: view → service (`analytics/services/`) → ORM. Views never touch
  the ORM for analytics and never contain aggregation logic.
- `settings.py` is split into `base` / `dev` / `prod` under
  `shopsight/settings/`. Default `DJANGO_SETTINGS_MODULE` is
  `shopsight.settings.dev`; wsgi/asgi default to `shopsight.settings.prod`.
- Cache: `django.core.cache` locmem, 5-min TTL, key built from all params.

## COMMANDS

```
python manage.py migrate
python manage.py seed_demo --orders 25000 --seed 42   # synthetic (Phase 2)
python manage.py load_olist --path data/olist/        # real CSVs (Phase 2)
python manage.py train_models                         # ML artifacts (Phase 6)
python manage.py create_demo_user                     # demo/demo1234 (Phase 7)
python manage.py runserver
```

## WORKFLOW

- Build strictly phase by phase. Do not pull work forward from a later phase.
- After each phase: `git add -A && git commit -m "Phase N: ..."`.
- Screenshots and fixed listing numbers depend on `seed_demo --seed 42`.
- Olist CSVs are never committed (non-commercial license); `.gitignore` blocks
  them. `seed_demo` is the default demo path.
