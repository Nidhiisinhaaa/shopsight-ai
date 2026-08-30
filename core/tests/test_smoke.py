"""Walk every URL as the demo user and assert 200. Runs on the session-scoped
2000-order seed (see conftest.py) with the ML models trained into a temp dir."""

import json
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

GET_URLS = [
    "/",
    "/delivery/",
    "/customers/",
    "/sellers/",
    "/reviews/",
    "/insights/",
    "/api/v1/kpis/",
    "/api/v1/revenue/timeseries/",
    "/api/v1/revenue/categories/",
    "/api/v1/revenue/states/",
    "/api/v1/delivery/kpis/",
    "/api/v1/delivery/distribution/",
    "/api/v1/delivery/states/",
    "/api/v1/delivery/accuracy/",
    "/api/v1/delivery/manifest-strip/",
    "/api/v1/customers/rfm-segments/",
    "/api/v1/customers/cohorts/",
    "/api/v1/reviews/distribution/",
    "/api/v1/reviews/delay-impact/",
    "/api/v1/sellers/",
    "/api/v1/ml/forecast/",
    "/api/v1/ml/segments/",
    "/api/v1/revenue/categories/?format=csv",
    "/reports/overview.pdf",
    "/api/schema/",
    "/api/docs/",
]


@pytest.mark.django_db
def test_every_url_returns_200_for_the_demo_user(client, settings, tmp_path):
    settings.ML_ARTIFACTS_DIR = str(tmp_path)
    call_command("train_models", stdout=StringIO())

    demo = get_user_model().objects.create_user("demo", password="demo1234")
    assert client.login(username="demo", password="demo1234")

    for url in GET_URLS:
        assert client.get(url).status_code == 200, url

    board = client.get("/api/v1/sellers/?page_size=1").json()["data"]
    sid = board["results"][0]["seller_id"]
    assert client.get(f"/api/v1/sellers/{sid}/").status_code == 200

    resp = client.post(
        "/api/v1/ml/delay/predict/",
        data=json.dumps(
            {"category": "toys", "seller_state": "SP", "customer_state": "BA"}
        ),
        content_type="application/json",
    )
    assert resp.status_code == 200
