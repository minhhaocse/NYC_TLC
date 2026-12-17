"""Unsupervised Zone Clustering & Validation Module (Gold Layer).

Reads multi-period 6-feature behavioral Function Vectors produced by `src/cluster/spark_cluster_marts.py`
and executes:
1. Z-score standardization (`StandardScaler`, mean=0, std=1) across the 6 behavioral features
   (strictly excluding latitude/longitude so zones group by urban function, not geography).
2. Primary Model: `KMeans(n_clusters=4, init="k-means++", n_init=10, random_state=42)`
   with deterministic centroid-profile mapping to business archetypes:
   - C0: Transit Hubs
   - C1: Midtown Core
   - C2: Late Night
   - C3: Outer Suburbs
   Plus K=2..8 Elbow & Silhouette curve validation.
3. Benchmark Model: `DBSCAN(eps=..., min_samples=5)` isolating extreme hubs/outliers as `-1`.
4. Exports compact Gold Parquet marts into `data/gold/clustering/` for DuckDB + Streamlit serving.
"""

import argparse
import logging
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN, KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from src.config import GOLD_DIR, LOGS_DIR, METADATA_DIR
from src.cluster.spark_cluster_marts import PERIOD_DEFINITIONS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOGS_DIR / "cluster_model.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("ZoneClusterModel")

CLUSTER_GOLD_DIR = GOLD_DIR / "clustering"

FEATURE_COLS: List[str] = [
    "avg_daily_pickups",
    "pickup_dropoff_ratio",
    "avg_trip_distance",
    "avg_tip_pct",
    "weekday_rush_share",
    "late_night_weekend_share",
]

FEATURE_LABELS: Dict[str, str] = {
    "avg_daily_pickups": "Avg Daily Pickups",
    "pickup_dropoff_ratio": "PU/DO Ratio",
    "avg_trip_distance": "Avg Trip Distance (mi)",
    "avg_tip_pct": "Avg Tip %",
    "weekday_rush_share": "Weekday Rush %",
    "late_night_weekend_share": "Late Night Wknd %",
}

KMEANS_OPS_META: Dict[str, Dict[str, str]] = {
    "C0": {
        "zone_group": "Transit Hubs",
        "key_characteristics": "Long trip distances, high tip %, steady all-day airport & terminal demand",
        "peak_window": "All-Day / Flight & Rail Waves",
        "dispatch_strategy": "Stage dedicated airport & terminal holding queues; sync driver staging with flight arrival waves.",
    },
    "C1": {
        "zone_group": "Midtown Core",
        "key_characteristics": "Highest daily pickup volume, short urban hops, dominant weekday rush share",
        "peak_window": "Mon-Fri 07:00-10:00 & 16:00-19:00",
        "dispatch_strategy": "Maximize rush-hour turnover; incentivize rapid short-trip relays and curb staging in Midtown.",
    },
    "C2": {
        "zone_group": "Late Night",
        "key_characteristics": "Highest Fri-Sun late-night & weekend share, vibrant nightlife/dining demand",
        "peak_window": "Fri-Sun 22:00-04:00",
        "dispatch_strategy": "Pre-position fleets 22:00-03:00 around nightlife districts; deploy dynamic surge dispatch.",
    },
    "C3": {
        "zone_group": "Outer Suburbs",
        "key_characteristics": "Lower pickup density, directional pickup/dropoff imbalance, longer residential trips",
        "peak_window": "Morning Outbound / Off-Peak Scheduled",
        "dispatch_strategy": "Prioritize pre-scheduled bookings, pooled dispatch, and return-trip pairing to cut deadhead.",
    },
}


def map_kmeans_clusters_to_business_labels(z_df: pd.DataFrame, raw_labels: np.ndarray) -> Dict[int, str]:
    """Deterministically maps raw K-Means cluster IDs (0..3) to C0..C3 based on centroid profiles."""
    temp = z_df.copy()
    temp["_raw"] = raw_labels
    centroids = temp.groupby("_raw")[FEATURE_COLS].mean()

    remaining = set(centroids.index.tolist())

    # 1. C1 (Midtown Core): highest daily pickup volume
    c1_raw = int(centroids.loc[list(remaining), "avg_daily_pickups"].idxmax())
    remaining.remove(c1_raw)

    # 2. C0 (Transit Hubs): highest trip distance among remaining clusters
    c0_raw = int(centroids.loc[list(remaining), "avg_trip_distance"].idxmax())
    remaining.remove(c0_raw)

    # 3. C2 (Late Night): highest late-night/weekend share among remaining 2 clusters
    c2_raw = int(centroids.loc[list(remaining), "late_night_weekend_share"].idxmax())
    remaining.remove(c2_raw)

    # 4. C3 (Outer Suburbs): final remaining cluster
    c3_raw = int(next(iter(remaining)))

    return {
        c0_raw: "C0",
        c1_raw: "C1",
        c2_raw: "C2",
        c3_raw: "C3",
    }


def calibrate_dbscan_eps(X_scaled: np.ndarray, min_samples: int = 5) -> float:
    """Finds an informative eps on the reference period yielding 2-6 dense clusters and 5-25% outliers."""
    best_eps = 1.25
    best_score = -1.0

    for eps in np.round(np.arange(0.75, 2.30, 0.05), 2):
        labels = DBSCAN(eps=float(eps), min_samples=min_samples).fit_predict(X_scaled)
        unique_clusters = [c for c in set(labels) if c != -1]
        n_clusters = len(unique_clusters)
        noise_frac = float(np.mean(labels == -1))

        if 2 <= n_clusters <= 6 and 0.04 <= noise_frac <= 0.25:
            non_noise_mask = labels != -1
            if np.sum(non_noise_mask) > n_clusters:
                sil = float(silhouette_score(X_scaled[non_noise_mask], labels[non_noise_mask]))
                if sil > best_score:
                    best_score = sil
                    best_eps = float(eps)

    if best_score < 0:
        # Relax noise constraint if strict range didn't match
        for eps in np.round(np.arange(0.60, 2.60, 0.05), 2):
            labels = DBSCAN(eps=float(eps), min_samples=min_samples).fit_predict(X_scaled)
            unique_clusters = [c for c in set(labels) if c != -1]
            if len(unique_clusters) >= 2 and float(np.mean(labels == -1)) <= 0.40:
                non_noise_mask = labels != -1
                if np.sum(non_noise_mask) > len(unique_clusters):
                    sil = float(silhouette_score(X_scaled[non_noise_mask], labels[non_noise_mask]))
                    if sil > best_score:
                        best_score = sil
                        best_eps = float(eps)

    logger.info(f"Calibrated DBSCAN eps={best_eps:.2f} (min_samples={min_samples}, ref non-noise silhouette={best_score:.4f})")
    return best_eps


def describe_dbscan_cluster(cluster_id: str, centroid_z: pd.Series) -> Dict[str, str]:
    """Generates descriptive Zone Group and operational guidance for a DBSCAN cluster."""
    if cluster_id == "-1":
        return {
            "zone_group": "Noise / Extreme Hubs",
            "key_characteristics": "Density outliers: airports, extreme Midtown hotspots, or skewed PU/DO zones",
            "peak_window": "Zone-Specific Peaks",
            "dispatch_strategy": "Apply bespoke per-zone rules (dedicated airport queues, event/terminal dispatch) outside standard baselines.",
        }

    top_feat = str(centroid_z.abs().idxmax())
    sign = "High" if centroid_z[top_feat] >= 0 else "Low"
    feat_name = FEATURE_LABELS.get(top_feat, top_feat)
    if centroid_z["avg_daily_pickups"] > 0.5:
        group_suffix = "High-Volume Urban Core"
        peak = "Weekday Rush & Daytime"
        strategy = "Maintain steady core fleet circulation with dynamic rebalancing toward adjacent deficit zones."
    elif centroid_z["late_night_weekend_share"] > 0.5:
        group_suffix = "Nightlife / Weekend"
        peak = "Fri-Sun 22:00-04:00"
        strategy = "Stage late-evening weekend coverage and surge incentives around dining and nightlife corridors."
    elif centroid_z["avg_trip_distance"] > 0.5:
        group_suffix = "Long-Haul / Corridor"
        peak = "All-Day & Commuter Waves"
        strategy = "Match long-distance riders with drivers seeking highway/airport return fares."
    else:
        group_suffix = f"Baseline ({sign} {feat_name})"
        peak = "Morning Outbound / Steady"
        strategy = "Serve via scheduled bookings and intra-borough dispatch to minimize empty cruising."

    return {
        "zone_group": f"{cluster_id}: {group_suffix}",
        "key_characteristics": f"Dense cluster anchored by {sign.lower()} {feat_name} (z={centroid_z[top_feat]:+.2f})",
        "peak_window": peak,
        "dispatch_strategy": strategy,
    }


def compute_dbscan_metrics(X_scaled: np.ndarray, labels: np.ndarray) -> Tuple[int, int, float, float]:
    """Computes K (non-noise clusters), noise count, silhouette score, and non-noise SSE."""
    non_noise_clusters = sorted([c for c in set(labels) if c != -1])
    k_clusters = len(non_noise_clusters)
    noise_count = int(np.sum(labels == -1))

    non_noise_mask = labels != -1
    if k_clusters >= 2 and int(np.sum(non_noise_mask)) > k_clusters:
        sil = float(silhouette_score(X_scaled[non_noise_mask], labels[non_noise_mask]))
    elif len(set(labels)) >= 2 and len(labels) > len(set(labels)):
        sil = float(silhouette_score(X_scaled, labels))
    else:
        sil = 0.0

    sse = 0.0
    for c in non_noise_clusters:
        pts = X_scaled[labels == c]
        centroid = pts.mean(axis=0)
        sse += float(np.sum((pts - centroid) ** 2))

    return k_clusters, noise_count, sil, sse


MIN_DAILY_PICKUPS_FOR_FIT = 1.0


def prepare_model_matrix(df: pd.DataFrame) -> np.ndarray:
    """Builds the 6-feature matrix and clips extreme small-sample PU/DO ratio outliers before Z-scoring.

    Micro-sample island zones (e.g., Rikers Island with 57 pickups and 1 dropoff) produce
    unbounded pickup_dropoff_ratio values (57.0 vs. [0.02, 1.45] across all other zones),
    which otherwise distort StandardScaler and collapse K-Means into a 1-zone singleton cluster.
    """
    x_model = df[FEATURE_COLS].copy()
    x_model["pickup_dropoff_ratio"] = x_model["pickup_dropoff_ratio"].clip(lower=0.05, upper=2.0)
    return x_model.values


def export_powerbi_star_schema_tables(centroids_out: pd.DataFrame, period_order: List[str]) -> None:
    """Exports Star Schema dimension and unpivoted profile Parquet tables for Power BI Desktop."""
    period_type_map = {p[0]: p[1] for p in PERIOD_DEFINITIONS}
    dim_period = pd.DataFrame(
        [
            {"time_period": p, "period_type": period_type_map[p], "sort_order": idx}
            for idx, p in enumerate(period_order, start=1)
        ]
    )
    dim_period.to_parquet(CLUSTER_GOLD_DIR / "dim_cluster_period.parquet", index=False)

    dim_algo = pd.DataFrame(
        [
            {"algorithm": "K-Means", "sort_order": 1},
            {"algorithm": "DBSCAN", "sort_order": 2},
        ]
    )
    dim_algo.to_parquet(CLUSTER_GOLD_DIR / "dim_cluster_algorithm.parquet", index=False)

    powerbi_dim_zone_path = GOLD_DIR / "powerbi" / "dim_taxi_zone.parquet"
    if powerbi_dim_zone_path.exists():
        dim_zone = pd.read_parquet(
            powerbi_dim_zone_path,
            columns=["location_id", "borough", "zone_name", "service_zone", "has_geometry"],
        )
        dim_zone = dim_zone[dim_zone["location_id"].between(1, 263)].copy()
    else:
        lookup_df = pd.read_csv(METADATA_DIR / "taxi_zone_lookup.csv")
        lookup_df = lookup_df[lookup_df["LocationID"].between(1, 263)].copy()
        lookup_df["location_id"] = lookup_df["LocationID"].astype(int)
        lookup_df["borough"] = lookup_df["Borough"].fillna("Unknown")
        lookup_df["zone_name"] = lookup_df["Zone"].fillna("Unknown")
        lookup_df["service_zone"] = lookup_df["service_zone"].fillna("Unknown")
        dup_mask = lookup_df.duplicated(subset=["zone_name"], keep=False)
        lookup_df.loc[dup_mask, "zone_name"] = (
            lookup_df.loc[dup_mask, "zone_name"] + " (#" + lookup_df.loc[dup_mask, "location_id"].astype(str) + ")"
        )
        lookup_df["has_geometry"] = True
        dim_zone = lookup_df[["location_id", "borough", "zone_name", "service_zone", "has_geometry"]].copy()
    dim_zone.to_parquet(CLUSTER_GOLD_DIR / "dim_cluster_zone.parquet", index=False)

    feature_rows = [
        {"feature_key": "avg_daily_pickups", "feature_label": "Avg Daily Pickups", "sort_order": 1},
        {"feature_key": "pickup_dropoff_ratio", "feature_label": "PU/DO Ratio", "sort_order": 2},
        {"feature_key": "avg_trip_distance", "feature_label": "Avg Distance (mi)", "sort_order": 3},
        {"feature_key": "avg_tip_pct", "feature_label": "Avg Tip %", "sort_order": 4},
        {"feature_key": "weekday_rush_share", "feature_label": "Weekday Rush %", "sort_order": 5},
        {"feature_key": "late_night_weekend_share", "feature_label": "Late Night Wknd %", "sort_order": 6},
    ]
    dim_feature = pd.DataFrame(feature_rows)
    dim_feature.to_parquet(CLUSTER_GOLD_DIR / "dim_cluster_feature.parquet", index=False)

    dim_metric = pd.DataFrame(
        [
            {"metric_id": "cluster_code", "metric_label": "Cluster Assignment", "sort_order": 1},
            {"metric_id": "avg_daily_pickups", "metric_label": "Avg Daily Pickups", "sort_order": 2},
            {"metric_id": "pickup_dropoff_ratio", "metric_label": "Pickup/Dropoff Ratio", "sort_order": 3},
            {"metric_id": "avg_trip_distance", "metric_label": "Avg Trip Distance (mi)", "sort_order": 4},
            {"metric_id": "avg_tip_pct", "metric_label": "Avg Tip %", "sort_order": 5},
            {"metric_id": "weekday_rush_share", "metric_label": "Weekday Rush Share %", "sort_order": 6},
            {"metric_id": "late_night_weekend_share", "metric_label": "Late Night Weekend Share %", "sort_order": 7},
        ]
    )
    dim_metric.to_parquet(CLUSTER_GOLD_DIR / "dim_metric_selector.parquet", index=False)

    feat_label_map = {r["feature_key"]: (r["feature_label"], r["sort_order"]) for r in feature_rows}
    long_rows: List[Dict] = []
    for _, crow in centroids_out.iterrows():
        for fkey in FEATURE_COLS:
            flabel, forder = feat_label_map[fkey]
            long_rows.append(
                {
                    "time_period": crow["time_period"],
                    "algorithm": crow["algorithm"],
                    "cluster_id": crow["cluster_id"],
                    "zone_group": crow["zone_group"],
                    "cluster_label": crow["cluster_label"],
                    "feature_key": fkey,
                    "feature_label": flabel,
                    "feature_order": forder,
                    "z_score": float(crow[f"z_{fkey}"]),
                    "raw_mean": float(crow[f"raw_{fkey}"]),
                }
            )
    pd.DataFrame(long_rows).to_parquet(CLUSTER_GOLD_DIR / "gold_cluster_profile_long.parquet", index=False)
    logger.info("Exported Power BI Star Schema tables (5 dims + gold_cluster_profile_long) to %s", CLUSTER_GOLD_DIR)


def enrich_powerbi_dim_taxi_zone(assignments_out: pd.DataFrame, ref_period: str) -> None:
    """Enriches `data/gold/powerbi/dim_taxi_zone.parquet` with Full Year K-Means cluster attributes."""
    dim_zone_path = GOLD_DIR / "powerbi" / "dim_taxi_zone.parquet"
    if not dim_zone_path.exists():
        logger.info("Skipping dim_taxi_zone enrichment: %s not found.", dim_zone_path)
        return

    dim_zone = pd.read_parquet(dim_zone_path)
    base_cols = [c for c in dim_zone.columns if c not in ("cluster_id", "cluster_group", "cluster_label")]
    dim_zone = dim_zone[base_cols].copy()

    km_ref = assignments_out[
        (assignments_out["time_period"] == ref_period) & (assignments_out["algorithm"] == "K-Means")
    ][["location_id", "cluster_id", "zone_group"]].copy()
    km_ref = km_ref.rename(columns={"zone_group": "cluster_group"})
    km_ref["cluster_label"] = km_ref["cluster_id"] + ": " + km_ref["cluster_group"]

    enriched = dim_zone.merge(km_ref, on="location_id", how="left")
    enriched["cluster_id"] = enriched["cluster_id"].fillna("Unassigned")
    enriched["cluster_group"] = enriched["cluster_group"].fillna("Unassigned / No Activity")
    enriched["cluster_label"] = enriched["cluster_label"].fillna("Unassigned")

    enriched.to_parquet(dim_zone_path, index=False)
    logger.info(
        "Enriched %s (%d rows) with %s K-Means cluster_id.",
        dim_zone_path,
        len(enriched),
        ref_period,
    )


def build_clustering_marts() -> None:
    """Runs K-Means and DBSCAN clustering across all periods and writes Gold Parquet marts."""
    features_path = CLUSTER_GOLD_DIR / "gold_cluster_zone_features.parquet"
    hourly_path = CLUSTER_GOLD_DIR / "monthly_zone_hourly.parquet"
    if not features_path.exists():
        raise FileNotFoundError(f"Missing {features_path}. Run `python -m src.cluster.spark_cluster_marts` first.")

    features_pdf = pd.read_parquet(features_path)
    hourly_pdf = pd.read_parquet(hourly_path) if hourly_path.exists() else pd.DataFrame()

    # Calibrate DBSCAN eps once on active zones of Full Year 2025 for consistent cross-period benchmarking
    ref_period = "Full Year 2025" if "Full Year 2025" in features_pdf["time_period"].values else features_pdf["time_period"].iloc[0]
    ref_df = features_pdf[features_pdf["time_period"] == ref_period]
    ref_active = ref_df[ref_df["avg_daily_pickups"] >= MIN_DAILY_PICKUPS_FOR_FIT]
    ref_scaled = StandardScaler().fit_transform(prepare_model_matrix(ref_active))
    dbscan_min_samples = 5
    dbscan_eps = calibrate_dbscan_eps(ref_scaled, min_samples=dbscan_min_samples)

    assignment_rows: List[pd.DataFrame] = []
    centroid_rows: List[Dict] = []
    kpi_rows: List[Dict] = []
    elbow_rows: List[Dict] = []

    period_order = [p[0] for p in PERIOD_DEFINITIONS if p[0] in set(features_pdf["time_period"].unique())]

    for period in period_order:
        df_p = features_pdf[features_pdf["time_period"] == period].copy().reset_index(drop=True)
        active_mask = (df_p["avg_daily_pickups"] >= MIN_DAILY_PICKUPS_FOR_FIT).values
        df_active = df_p.loc[active_mask].copy().reset_index(drop=True)

        scaler = StandardScaler().fit(prepare_model_matrix(df_active))
        X_active = scaler.transform(prepare_model_matrix(df_active))
        X_all = scaler.transform(prepare_model_matrix(df_p))

        z_active_df = pd.DataFrame(X_active, columns=FEATURE_COLS)
        z_all_df = pd.DataFrame(X_all, columns=FEATURE_COLS)
        for col in FEATURE_COLS:
            df_p[f"z_{col}"] = z_all_df[col].values

        # ----------------------------------------------------------------------
        # 1. Primary Model: K-Means (K=4) fit on active zones + predict all 261 zones
        # ----------------------------------------------------------------------
        for k in range(2, 9):
            km_k = KMeans(n_clusters=k, init="k-means++", n_init=10, random_state=42)
            lbl_k = km_k.fit_predict(X_active)
            sil_k = float(silhouette_score(X_active, lbl_k))
            elbow_rows.append(
                {
                    "time_period": period,
                    "k": k,
                    "inertia": round(float(km_k.inertia_), 4),
                    "silhouette_score": round(sil_k, 4),
                }
            )
            if k == 4:
                km4 = km_k
                km4_active_labels = lbl_k
                km4_sil = sil_k

        label_map = map_kmeans_clusters_to_business_labels(z_active_df, km4_active_labels)
        km4_all_labels = km4.predict(X_all)
        km_assigned = [label_map[int(lbl)] for lbl in km4_all_labels]

        km_df = df_p.copy()
        km_df["algorithm"] = "K-Means"
        km_df["cluster_id"] = km_assigned
        km_df["zone_group"] = km_df["cluster_id"].map(lambda c: KMEANS_OPS_META[c]["zone_group"])
        assignment_rows.append(km_df)

        total_period_pickups = float(km_df["total_pickups"].sum())
        kpi_rows.append(
            {
                "time_period": period,
                "period_type": str(df_p["period_type"].iloc[0]),
                "algorithm": "K-Means",
                "chosen_k": 4,
                "noise_zones": 0,
                "total_zones": int(len(km_df)),
                "silhouette_score": round(km4_sil, 4),
                "within_cluster_sse": round(float(km4.inertia_), 2),
                "total_cleaned_pickups": int(total_period_pickups),
                "dbscan_eps": None,
                "dbscan_min_samples": None,
            }
        )

        for cid in ["C0", "C1", "C2", "C3"]:
            sub = km_df[km_df["cluster_id"] == cid]
            sub_fit = sub[sub["avg_daily_pickups"] >= MIN_DAILY_PICKUPS_FOR_FIT]
            stats_src = sub_fit if len(sub_fit) > 0 else sub
            meta = KMEANS_OPS_META[cid]
            row = {
                "time_period": period,
                "algorithm": "K-Means",
                "cluster_id": cid,
                "zone_group": meta["zone_group"],
                "zone_count": int(len(sub)),
                "total_pickups": int(sub["total_pickups"].sum()),
                "pickup_share_pct": round((float(sub["total_pickups"].sum()) / total_period_pickups) * 100.0, 2),
                "key_characteristics": meta["key_characteristics"],
                "peak_window": meta["peak_window"],
                "dispatch_strategy": meta["dispatch_strategy"],
            }
            for col in FEATURE_COLS:
                row[f"raw_{col}"] = round(float(stats_src[col].mean()), 4) if len(stats_src) > 0 else 0.0
                row[f"z_{col}"] = round(float(stats_src[f"z_{col}"].mean()), 4) if len(stats_src) > 0 else 0.0
            centroid_rows.append(row)

        # ----------------------------------------------------------------------
        # 2. Benchmark Model: DBSCAN (fit on active zones, micro-zones assigned -1 Noise)
        # ----------------------------------------------------------------------
        db_active_labels = DBSCAN(eps=dbscan_eps, min_samples=dbscan_min_samples).fit_predict(X_active)
        db_k, _, db_sil, db_sse = compute_dbscan_metrics(X_active, db_active_labels)

        # Map active-zone labels back to full 261-zone array (inactive micro-zones default to -1 Noise)
        db_all_labels = np.full(len(df_p), -1, dtype=int)
        db_all_labels[active_mask] = db_active_labels

        # Order non-noise clusters by descending average daily pickups so D0 is largest dense cluster
        non_noise_ids = sorted(
            [c for c in set(db_active_labels) if c != -1],
            key=lambda c: float(df_active.loc[db_active_labels == c, "avg_daily_pickups"].mean()),
            reverse=True,
        )
        db_map: Dict[int, str] = {-1: "-1"}
        for idx, raw_c in enumerate(non_noise_ids):
            db_map[int(raw_c)] = f"D{idx}"

        db_df = df_p.copy()
        db_df["algorithm"] = "DBSCAN"
        db_df["cluster_id"] = [db_map[int(lbl)] for lbl in db_all_labels]
        total_noise_zones = int((db_df["cluster_id"] == "-1").sum())

        # Build centroid metadata first so we can map zone_group cleanly
        ordered_db_cids = [f"D{i}" for i in range(len(non_noise_ids))] + (["-1"] if total_noise_zones > 0 else [])
        db_group_map: Dict[str, str] = {}
        for cid in ordered_db_cids:
            sub = db_df[db_df["cluster_id"] == cid]
            sub_fit = sub[sub["avg_daily_pickups"] >= MIN_DAILY_PICKUPS_FOR_FIT]
            stats_src = sub_fit if len(sub_fit) > 0 else sub
            z_mean = stats_src[[f"z_{c}" for c in FEATURE_COLS]].mean()
            z_mean.index = FEATURE_COLS
            meta = describe_dbscan_cluster(cid, z_mean)
            db_group_map[cid] = meta["zone_group"]
            row = {
                "time_period": period,
                "algorithm": "DBSCAN",
                "cluster_id": cid,
                "zone_group": meta["zone_group"],
                "zone_count": int(len(sub)),
                "total_pickups": int(sub["total_pickups"].sum()),
                "pickup_share_pct": round((float(sub["total_pickups"].sum()) / total_period_pickups) * 100.0, 2),
                "key_characteristics": meta["key_characteristics"],
                "peak_window": meta["peak_window"],
                "dispatch_strategy": meta["dispatch_strategy"],
            }
            for col in FEATURE_COLS:
                row[f"raw_{col}"] = round(float(stats_src[col].mean()), 4)
                row[f"z_{col}"] = round(float(stats_src[f"z_{col}"].mean()), 4)
            centroid_rows.append(row)

        db_df["zone_group"] = db_df["cluster_id"].map(db_group_map)
        assignment_rows.append(db_df)

        kpi_rows.append(
            {
                "time_period": period,
                "period_type": str(df_p["period_type"].iloc[0]),
                "algorithm": "DBSCAN",
                "chosen_k": int(db_k),
                "noise_zones": total_noise_zones,
                "total_zones": int(len(db_df)),
                "silhouette_score": round(db_sil, 4),
                "within_cluster_sse": round(db_sse, 2),
                "total_cleaned_pickups": int(total_period_pickups),
                "dbscan_eps": dbscan_eps,
                "dbscan_min_samples": dbscan_min_samples,
            }
        )

    assignments_out = pd.concat(assignment_rows, ignore_index=True)
    assignments_out["cluster_label"] = assignments_out["cluster_id"] + " · " + assignments_out["zone_group"]
    assignments_out["cluster_code"] = assignments_out["cluster_id"].map(
        lambda c: -1 if c == "-1" else int(c[1:])
    ).astype("int64")

    centroids_out = pd.DataFrame(centroid_rows)
    centroids_out["cluster_label"] = centroids_out["cluster_id"] + " · " + centroids_out["zone_group"]
    kpis_out = pd.DataFrame(kpi_rows)
    elbow_out = pd.DataFrame(elbow_rows)

    assignments_out.to_parquet(CLUSTER_GOLD_DIR / "gold_cluster_zone_assignments.parquet", index=False)
    centroids_out.to_parquet(CLUSTER_GOLD_DIR / "gold_cluster_centroids.parquet", index=False)
    kpis_out.to_parquet(CLUSTER_GOLD_DIR / "gold_cluster_kpis.parquet", index=False)
    elbow_out.to_parquet(CLUSTER_GOLD_DIR / "gold_cluster_elbow.parquet", index=False)

    # Export Power BI Star Schema Dimensions & Unpivoted Behavioral Profile Fact
    export_powerbi_star_schema_tables(centroids_out, period_order)
    enrich_powerbi_dim_taxi_zone(assignments_out, ref_period)

    # Build 24-hour pickup rhythm per cluster
    if not hourly_pdf.empty:
        period_months_map = {p[0]: p[2] for p in PERIOD_DEFINITIONS}
        hourly_frames: List[pd.DataFrame] = []
        for period in period_order:
            months_in_p = period_months_map[period]
            h_sub = hourly_pdf[hourly_pdf["year_month"].isin(months_in_p)]
            h_zone = h_sub.groupby(["location_id", "hour_of_day"], as_index=False)["pickups"].sum()

            a_sub = assignments_out[assignments_out["time_period"] == period][
                ["algorithm", "location_id", "cluster_id", "zone_group", "cluster_label"]
            ]
            merged_h = a_sub.merge(h_zone, on="location_id", how="inner")
            agg_h = (
                merged_h.groupby(["algorithm", "cluster_id", "zone_group", "cluster_label", "hour_of_day"], as_index=False)["pickups"]
                .sum()
            )
            agg_h["time_period"] = period
            cluster_totals = agg_h.groupby(["algorithm", "cluster_id"])["pickups"].transform("sum")
            agg_h["hourly_share_pct"] = (agg_h["pickups"] / cluster_totals.clip(lower=1)) * 100.0
            hourly_frames.append(agg_h)

        hourly_out = pd.concat(hourly_frames, ignore_index=True)
        hourly_out.to_parquet(CLUSTER_GOLD_DIR / "gold_cluster_hourly_profile.parquet", index=False)

    # Print Full Year / Reference summary
    print("\n" + "=" * 85)
    print(f"       ZONE CLUSTER OUTLOOK — MODEL VALIDATION SUMMARY ({ref_period})")
    print("=" * 85)
    print(kpis_out[kpis_out["time_period"] == ref_period].to_string(index=False))
    print("\n--- K-Means Cluster Profiles ---")
    km_c = centroids_out[(centroids_out["time_period"] == ref_period) & (centroids_out["algorithm"] == "K-Means")]
    print(
        km_c[
            [
                "cluster_id",
                "zone_group",
                "zone_count",
                "pickup_share_pct",
                "raw_avg_daily_pickups",
                "raw_pickup_dropoff_ratio",
                "raw_avg_trip_distance",
                "raw_avg_tip_pct",
                "raw_weekday_rush_share",
                "raw_late_night_weekend_share",
            ]
        ].to_string(index=False)
    )
    print("=" * 85 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NYC TLC Unsupervised Zone Clustering Model")
    parser.parse_args()
    build_clustering_marts()
