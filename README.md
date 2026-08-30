# ShopSight AI

E-commerce analytics dashboard built on Django 5 + DRF + Django templates +
Chart.js. Ingests marketplace order data and surfaces revenue trends, delivery
performance, customer segmentation, seller performance and review sentiment.

> Full setup docs land in Phase 8. This is a scaffold stub.

## Quick start

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux:    source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo            # synthetic demo data
python manage.py train_models         # ML artifacts for the /insights/ page
python manage.py create_demo_user     # login: demo / demo1234
python manage.py runserver
```

The dashboard requires a login. `create_demo_user` prints the credentials
(`demo` / `demo1234`); it is an internal tool with no sign-up flow. For admin
access run `python manage.py createsuperuser`.

Every chart has a **Download CSV** control (`/api/v1/<endpoint>/?format=csv`),
and the Overview page has an **Export report (PDF)** button.

## Dataset

The Olist Brazilian E-Commerce CSVs are **not bundled** (Kaggle license is
non-commercial). Download them yourself and load with `python manage.py
load_olist --path data/olist/` (Phase 2). `seed_demo` is the default demo path
and needs no external data.

Kaggle: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
