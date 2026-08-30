"""Customer segmentation: KMeans on log-transformed, scaled RFM. k is chosen
from 3-8 by silhouette score; clusters are auto-named against the population
median."""

import datetime as dt

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from analytics import services

from ._artifacts import load_artifact, save_artifact

FEATURE_COLS = ["recency_days", "frequency", "monetary"]
K_RANGE = range(3, 9)
MIN_CUSTOMERS = 50


def _rfm_frame():
    rows = services.rfm_table(dt.date(2000, 1, 1), dt.date.today())["customers"]
    return pd.DataFrame(rows)


def _name_cluster(means, medians):
    """Readable name from the cluster centroid vs the population median."""
    value = "High value" if means["monetary"] >= medians["monetary"] else "Low value"
    recency, med_recency = means["recency_days"], medians["recency_days"]
    if recency <= med_recency * 0.5:
        state = "active"
    elif recency <= med_recency:
        state = "cooling"
    else:
        state = "at risk"
    if value == "High value" and means["frequency"] >= medians["frequency"] * 1.5:
        value = "High value, repeat"
    return f"{value}, {state}"


def train():
    df = _rfm_frame()
    if len(df) < MIN_CUSTOMERS:
        raise ValueError(f"need >= {MIN_CUSTOMERS} customers, have {len(df)}")

    x = np.log1p(df[FEATURE_COLS].to_numpy(dtype=float))
    scaler = StandardScaler().fit(x)
    xs = scaler.transform(x)

    best = None
    for k in K_RANGE:
        km = KMeans(n_clusters=k, n_init=10, random_state=42).fit(xs)
        score = silhouette_score(xs, km.labels_)
        if best is None or score > best["score"]:
            best = {"k": k, "score": float(score), "model": km}

    df["cluster"] = best["model"].labels_
    medians = df[FEATURE_COLS].median()
    total_monetary = float(df["monetary"].sum()) or 1.0

    profiles = []
    for cluster in sorted(df["cluster"].unique()):
        g = df[df["cluster"] == cluster]
        profiles.append(
            {
                "cluster": int(cluster),
                "segment": _name_cluster(g[FEATURE_COLS].mean(), medians),
                "size": int(len(g)),
                "avg_recency_days": round(float(g["recency_days"].mean()), 1),
                "avg_frequency": round(float(g["frequency"].mean()), 2),
                "avg_monetary": round(float(g["monetary"].mean()), 2),
                "revenue_share": round(float(g["monetary"].sum()) / total_monetary, 4),
            }
        )

    path = save_artifact(
        "segmentation",
        {
            "model": best["model"],
            "scaler": scaler,
            "feature_cols": FEATURE_COLS,
            "k": best["k"],
            "silhouette": round(best["score"], 4),
            "profiles": profiles,
            "medians": medians.to_dict(),
            "total_customers": int(len(df)),
        },
    )
    return {
        "artifact": path,
        "row_count": len(df),
        "metrics": {
            "k": best["k"],
            "silhouette": round(best["score"], 4),
            "clusters": len(profiles),
        },
    }


def predict_segments():
    art = load_artifact("segmentation")
    return {
        "k": art["k"],
        "silhouette": art["silhouette"],
        "total_customers": art["total_customers"],
        "clusters": art["profiles"],
    }
