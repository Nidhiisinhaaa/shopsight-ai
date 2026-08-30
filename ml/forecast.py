"""Daily-revenue forecasting with a feature-engineered GradientBoostingRegressor.

No Prophet, no statsmodels: day-of-week, month, lag 1/7/14/28 and rolling
7/28-day means, forecast recursively 30 days ahead.
"""

import numpy as np
import pandas as pd
from django.db.models import F, Sum
from django.db.models.functions import TruncDate
from sklearn.ensemble import GradientBoostingRegressor

from orders.models import OrderItem

from ._artifacts import EXCLUDED_STATUSES, load_artifact, save_artifact

FEATURES = [
    "dow", "month", "lag_1", "lag_7", "lag_14", "lag_28", "roll_7", "roll_28",
]
HOLDOUT_DAYS = 60
HORIZON = 30
MIN_DAYS = 120


def _daily_revenue_series():
    rows = list(
        OrderItem.objects.exclude(order__status__in=EXCLUDED_STATUSES)
        .annotate(d=TruncDate("order__purchased_at"))
        .values("d")
        .annotate(rev=Sum(F("price") + F("freight_value")))
        .order_by("d")
    )
    if not rows:
        raise ValueError("no revenue data to train the forecaster")
    df = pd.DataFrame(rows)
    df["d"] = pd.to_datetime(df["d"])
    s = df.set_index("d")["rev"].astype(float)
    full = pd.date_range(s.index.min(), s.index.max(), freq="D")
    return s.reindex(full, fill_value=0.0)


def _featurize(s):
    df = pd.DataFrame(index=s.index)
    df["y"] = s.values
    df["dow"] = s.index.dayofweek
    df["month"] = s.index.month
    for lag in (1, 7, 14, 28):
        df[f"lag_{lag}"] = s.shift(lag)
    df["roll_7"] = s.shift(1).rolling(7).mean()
    df["roll_28"] = s.shift(1).rolling(28).mean()
    return df.dropna()


def _fit(s):
    frame = _featurize(s)
    model = GradientBoostingRegressor(random_state=42)
    model.fit(frame[FEATURES], frame["y"])
    return model


def _forecast_ahead(model, series, horizon):
    s = series.copy()
    out = []
    for _ in range(horizon):
        nd = s.index[-1] + pd.Timedelta(days=1)
        row = {
            "dow": nd.dayofweek,
            "month": nd.month,
            "lag_1": s.iloc[-1],
            "lag_7": s.iloc[-7],
            "lag_14": s.iloc[-14],
            "lag_28": s.iloc[-28],
            "roll_7": s.iloc[-7:].mean(),
            "roll_28": s.iloc[-28:].mean(),
        }
        yhat = max(0.0, float(model.predict(pd.DataFrame([row])[FEATURES])[0]))
        s.loc[nd] = yhat
        out.append((nd, yhat))
    return out


def train():
    s = _daily_revenue_series()
    if len(s) < MIN_DAYS:
        raise ValueError(f"need >= {MIN_DAYS} days of history, have {len(s)}")

    train_s = s.iloc[:-HOLDOUT_DAYS]
    actual = s.iloc[-HOLDOUT_DAYS:].to_numpy()
    eval_model = _fit(train_s)
    pred = np.array([v for _, v in _forecast_ahead(eval_model, train_s, HOLDOUT_DAYS)])

    mae = float(np.mean(np.abs(actual - pred)))
    mask = actual > 0
    mape = (
        float(np.mean(np.abs((actual[mask] - pred[mask]) / actual[mask])))
        if mask.any()
        else None
    )
    naive = np.full(HOLDOUT_DAYS, float(train_s.iloc[-1]))
    naive_mae = float(np.mean(np.abs(actual - naive)))

    prod_model = _fit(s)
    history = [(d.strftime("%Y-%m-%d"), float(v)) for d, v in s.items()]
    path = save_artifact(
        "forecast",
        {"model": prod_model, "history": history, "features": FEATURES},
    )
    return {
        "artifact": path,
        "row_count": len(s),
        "metrics": {
            "mae": round(mae, 2),
            "mape": round(mape, 4) if mape is not None else None,
            "naive_mae": round(naive_mae, 2),
            "holdout_days": HOLDOUT_DAYS,
        },
    }


def predict_forecast():
    art = load_artifact("forecast")
    hist = art["history"]
    idx = pd.to_datetime([h[0] for h in hist])
    s = pd.Series([h[1] for h in hist], index=idx)
    forecast = _forecast_ahead(art["model"], s, HORIZON)
    return {
        "history": [{"date": h[0], "revenue": round(h[1], 2)} for h in hist],
        "forecast": [
            {"date": d.strftime("%Y-%m-%d"), "revenue": round(v, 2)}
            for d, v in forecast
        ],
    }
