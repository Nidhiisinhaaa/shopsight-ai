"""Delivery-delay classifier: predict is_late from features known at purchase
time. RandomForest with balanced class weights."""

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from orders.models import OrderItem

from ._artifacts import load_artifact, save_artifact

CAT_COLS = ["category", "seller_state", "customer_state"]
NUM_COLS = [
    "price", "freight_value", "weight_g", "length_cm", "height_cm", "width_cm",
    "estimated_days", "purchase_weekday", "purchase_month", "same_state",
]
MIN_ROWS = 200


def _frame():
    rows = list(
        OrderItem.objects.filter(
            item_seq=1,
            order__status="delivered",
            order__delivered_at__isnull=False,
            order__estimated_delivery_at__isnull=False,
        ).values(
            "price",
            "freight_value",
            "product__weight_g",
            "product__length_cm",
            "product__height_cm",
            "product__width_cm",
            "product__category_en",
            "seller__state",
            "order__customer__state",
            "order__purchased_at",
            "order__estimated_delivery_at",
            "order__delivered_at",
        )
    )
    if not rows:
        raise ValueError("no delivered orders with an estimate to train on")
    df = pd.DataFrame(rows).rename(
        columns={
            "product__weight_g": "weight_g",
            "product__length_cm": "length_cm",
            "product__height_cm": "height_cm",
            "product__width_cm": "width_cm",
            "product__category_en": "category",
            "seller__state": "seller_state",
            "order__customer__state": "customer_state",
        }
    )
    for col in ("weight_g", "length_cm", "height_cm", "width_cm"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    df["price"] = df["price"].astype(float)
    df["freight_value"] = df["freight_value"].astype(float)

    purchased = pd.to_datetime(df["order__purchased_at"], utc=True)
    estimated = pd.to_datetime(df["order__estimated_delivery_at"], utc=True)
    delivered = pd.to_datetime(df["order__delivered_at"], utc=True)
    df["purchase_weekday"] = purchased.dt.dayofweek
    df["purchase_month"] = purchased.dt.month
    df["estimated_days"] = (estimated - purchased).dt.total_seconds() / 86400
    df["category"] = df["category"].fillna("unknown").replace("", "unknown")
    df["seller_state"] = df["seller_state"].fillna("??").replace("", "??")
    df["customer_state"] = df["customer_state"].fillna("??").replace("", "??")
    df["same_state"] = (df["seller_state"] == df["customer_state"]).astype(int)
    df["is_late"] = (delivered > estimated).astype(int)
    return df


def _build_pipe():
    pre = ColumnTransformer(
        [
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", min_frequency=10),
                CAT_COLS,
            ),
            ("num", "passthrough", NUM_COLS),
        ],
        remainder="drop",
    )
    clf = RandomForestClassifier(
        n_estimators=200, class_weight="balanced", random_state=42, n_jobs=-1
    )
    return Pipeline([("pre", pre), ("clf", clf)])


def _defaults(df):
    out = {c: float(df[c].median()) for c in NUM_COLS}
    for c in CAT_COLS:
        out[c] = str(df[c].mode().iloc[0])
    return out


def train():
    df = _frame()
    if len(df) < MIN_ROWS or df["is_late"].nunique() < 2:
        raise ValueError("insufficient or single-class data for the delay classifier")

    x = df[CAT_COLS + NUM_COLS]
    y = df["is_late"]
    x_tr, x_te, y_tr, y_te = train_test_split(
        x, y, test_size=0.25, random_state=42, stratify=y
    )
    pipe = _build_pipe().fit(x_tr, y_tr)
    pred = pipe.predict(x_te)
    proba = pipe.predict_proba(x_te)[:, 1]

    names = pipe.named_steps["pre"].get_feature_names_out()
    ranked = sorted(
        zip(names, pipe.named_steps["clf"].feature_importances_),
        key=lambda t: t[1],
        reverse=True,
    )[:12]
    importances = [
        {"feature": str(n), "importance": round(float(v), 4)} for n, v in ranked
    ]

    metrics = {
        "precision": round(float(precision_score(y_te, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_te, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_te, pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_te, proba)), 4),
        "majority_f1": round(
            float(f1_score(y_te, np.zeros_like(y_te), zero_division=0)), 4
        ),
        "positive_rate": round(float(y.mean()), 4),
        "top_importances": importances,
    }

    prod = _build_pipe().fit(x, y)
    path = save_artifact(
        "delay",
        {
            "pipe": prod,
            "cat_cols": CAT_COLS,
            "num_cols": NUM_COLS,
            "defaults": _defaults(df),
            "importances": importances,
        },
    )
    return {"artifact": path, "row_count": len(df), "metrics": metrics}


def _risk_label(p):
    if p < 0.2:
        return "low risk"
    if p < 0.4:
        return "moderate risk"
    if p < 0.6:
        return "elevated risk"
    return "high risk"


def predict_delay(payload):
    art = load_artifact("delay")
    row = dict(art["defaults"])
    for key, value in (payload or {}).items():
        if value is not None and value != "":
            row[key] = value
    if "seller_state" in row and "customer_state" in row:
        row["same_state"] = int(str(row["seller_state"]) == str(row["customer_state"]))
    frame = pd.DataFrame([{c: row[c] for c in art["cat_cols"] + art["num_cols"]}])
    prob = float(art["pipe"].predict_proba(frame)[0][1])
    return {
        "probability": round(prob, 4),
        "risk_label": _risk_label(prob),
        "is_late_predicted": prob >= 0.5,
        "top_importances": art["importances"],
    }
