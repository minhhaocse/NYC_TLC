"""PySpark Feature Engineering Module for Zone Cluster Outlook (Gold Layer).

This module processes raw NYC TLC Bronze Parquet datasets (`yellow`, `green`, `fhvhv`)
month-by-month using Apache Spark to produce clean, Z-score-ready behavioral Function Vectors
for unsupervised clustering (`K-Means` and `DBSCAN`):

1. Loads raw heterogeneous Bronze Parquet columns per fleet via `FLEET_CONFIG`.
2. Cleans missing values, non-positive fares/distances, negative tips, and out-of-month timestamps.
3. Applies the 1.5 * IQR rule separately on `trip_distance` and `fare_amount` per month.
4. Aggregates additive per-zone monthly sufficient statistics (pickups, dropoffs, distance sum,
   tip-% sum, weekday rush pickups [Mon-Fri 07-10 & 16-19], and weekend late-night pickups
   [Fri-Sun 22:00-04:00]) plus 24-hour pickup profiles.
5. Rolls up monthly statistics into 17 analytical periods (`Full Year 2025`, `Q1`-`Q4 2025`, and
   `2025-01`..`2025-12`) joined with NYC Taxi Zone metadata (excluding lat/lon from features).
"""

import argparse
import calendar
from datetime import datetime
import json
import logging
from pathlib import Path
import shutil
import time
from typing import Dict, List, Tuple

import pandas as pd
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, IntegerType, TimestampType

from src.etl.spark_cleaner import ensure_windows_hadoop_env, get_spark_session

ensure_windows_hadoop_env()

from src.config import BRONZE_DIR, FLEET_CONFIG, GOLD_DIR, LOGS_DIR, METADATA_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOGS_DIR / "spark_cluster_marts.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("SparkClusterMarts")

CLUSTER_GOLD_DIR = GOLD_DIR / "clustering"
DEFAULT_FLEETS = ["yellow", "green", "fhvhv"]
MIN_VALID_ZONE_ID = 1
MAX_VALID_ZONE_ID = 263

PERIOD_DEFINITIONS: List[Tuple[str, str, List[str]]] = [
    ("Full Year 2025", "full_year", [f"2025-{m:02d}" for m in range(1, 13)]),
    ("Q1 2025", "quarter", ["2025-01", "2025-02", "2025-03"]),
    ("Q2 2025", "quarter", ["2025-04", "2025-05", "2025-06"]),
    ("Q3 2025", "quarter", ["2025-07", "2025-08", "2025-09"]),
    ("Q4 2025", "quarter", ["2025-10", "2025-11", "2025-12"]),
] + [(f"2025-{m:02d}", "month", [f"2025-{m:02d}"]) for m in range(1, 13)]


def generate_month_range(start_ym: str, end_ym: str) -> List[str]:
    """Generates an inclusive list of YYYY-MM strings between start and end."""
    start_dt = datetime.strptime(start_ym, "%Y-%m")
    end_dt = datetime.strptime(end_ym, "%Y-%m")
    if start_dt > end_dt:
        raise ValueError(f"Start month ({start_ym}) must be <= end month ({end_ym})")
    months: List[str] = []
    curr = start_dt
    while curr <= end_dt:
        months.append(curr.strftime("%Y-%m"))
        year = curr.year + (1 if curr.month == 12 else 0)
        month = 1 if curr.month == 12 else curr.month + 1
        curr = datetime(year, month, 1)
    return months


def write_single_parquet_spark(df: DataFrame, target_file: Path) -> Path:
    """Writes a Spark DataFrame as a single compact Parquet file."""
    CLUSTER_GOLD_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = target_file.parent / f"_tmp_{target_file.stem}"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)

    df.coalesce(1).write.mode("overwrite").parquet(str(tmp_dir))

    part_files = list(tmp_dir.glob("part-*.parquet"))
    if not part_files:
        raise RuntimeError(f"Spark produced no part-*.parquet files inside {tmp_dir}")

    if target_file.exists():
        target_file.unlink()
    shutil.move(str(part_files[0]), str(target_file))
    shutil.rmtree(tmp_dir, ignore_errors=True)

    size_mb = target_file.stat().st_size / (1024 * 1024)
    logger.info(f"Saved single Parquet ({size_mb:.2f} MB): {target_file}")
    return target_file


def load_month_raw_trips(spark: SparkSession, year_month: str, fleets: List[str]) -> DataFrame:
    """Loads and harmonizes minimal clustering columns across fleets for a target month."""
    fleet_dfs: List[DataFrame] = []
    for fleet in fleets:
        if fleet not in FLEET_CONFIG:
            raise ValueError(f"Unknown fleet: {fleet}")
        cfg = FLEET_CONFIG[fleet]
        prefix = cfg["file_prefix"]
        bronze_path = BRONZE_DIR / fleet / year_month / f"{prefix}_{year_month}.parquet"
        if not bronze_path.exists():
            raise FileNotFoundError(f"Bronze Parquet not found: {bronze_path}. Run src.etl.ingestion first.")

        raw_df = spark.read.parquet(str(bronze_path))
        cols = set(raw_df.columns)

        def get_col(col_name: str):
            if col_name and col_name in cols:
                return F.col(col_name)
            return F.lit(None)

        projected = raw_df.select(
            F.lit(fleet).alias("fleet_type"),
            get_col(cfg["pickup_datetime_col"]).cast(TimestampType()).alias("pickup_at"),
            get_col(cfg["pickup_zone_col"]).cast(IntegerType()).alias("pickup_zone_id"),
            get_col(cfg["dropoff_zone_col"]).cast(IntegerType()).alias("dropoff_zone_id"),
            get_col(cfg["distance_col"]).cast(DoubleType()).alias("trip_distance"),
            get_col(cfg["fare_amount_col"]).cast(DoubleType()).alias("fare_amount"),
            get_col(cfg["tip_amount_col"]).cast(DoubleType()).alias("tip_amount"),
        )
        fleet_dfs.append(projected)

    combined = fleet_dfs[0]
    for df in fleet_dfs[1:]:
        combined = combined.unionByName(df)
    return combined


def clean_and_iqr_filter(raw_df: DataFrame, year_month: str) -> Tuple[DataFrame, Dict]:
    """Filters missing/invalid values and applies 1.5 * IQR outlier bounds on distance and fare."""
    target_year, target_month = map(int, year_month.split("-"))
    days_in_month = calendar.monthrange(target_year, target_month)[1]

    raw_rows = raw_df.count()

    base_valid = raw_df.filter(
        F.col("pickup_at").isNotNull()
        & (F.year("pickup_at") == target_year)
        & (F.month("pickup_at") == target_month)
        & F.col("pickup_zone_id").isNotNull()
        & F.col("dropoff_zone_id").isNotNull()
        & F.col("trip_distance").isNotNull()
        & F.col("fare_amount").isNotNull()
        & F.col("tip_amount").isNotNull()
        & (F.col("fare_amount") > 0.0)
        & (F.col("trip_distance") > 0.0)
        & (F.col("tip_amount") >= 0.0)
    )
    post_null_fare_rows = base_valid.count()

    if post_null_fare_rows == 0:
        raise RuntimeError(f"Zero valid rows remaining after null/fare filtering for {year_month}.")

    quantiles = base_valid.approxQuantile(["trip_distance", "fare_amount"], [0.25, 0.75], 0.001)
    dist_q1, dist_q3 = float(quantiles[0][0]), float(quantiles[0][1])
    fare_q1, fare_q3 = float(quantiles[1][0]), float(quantiles[1][1])

    dist_iqr = dist_q3 - dist_q1
    dist_lower = max(0.0, dist_q1 - 1.5 * dist_iqr)
    dist_upper = dist_q3 + 1.5 * dist_iqr

    fare_iqr = fare_q3 - fare_q1
    fare_lower = max(0.0, fare_q1 - 1.5 * fare_iqr)
    fare_upper = fare_q3 + 1.5 * fare_iqr

    iqr_filtered = base_valid.filter(
        (F.col("trip_distance") >= dist_lower)
        & (F.col("trip_distance") <= dist_upper)
        & (F.col("fare_amount") >= fare_lower)
        & (F.col("fare_amount") <= fare_upper)
    )
    post_iqr_rows = iqr_filtered.count()
    extreme_tip_rows = iqr_filtered.filter(F.col("tip_amount") > (F.col("fare_amount") * 2.0)).count()

    audit = {
        "year_month": year_month,
        "days_in_month": days_in_month,
        "raw_rows": int(raw_rows),
        "post_null_and_fare_rows": int(post_null_fare_rows),
        "post_iqr_rows": int(post_iqr_rows),
        "iqr_removed_rows": int(post_null_fare_rows - post_iqr_rows),
        "extreme_tip_rows_gt_200pct": int(extreme_tip_rows),
        "retention_pct": round((post_iqr_rows / raw_rows) * 100.0, 2) if raw_rows > 0 else 0.0,
        "dist_q1": round(dist_q1, 4),
        "dist_q3": round(dist_q3, 4),
        "dist_lower": round(dist_lower, 4),
        "dist_upper": round(dist_upper, 4),
        "fare_q1": round(fare_q1, 4),
        "fare_q3": round(fare_q3, 4),
        "fare_lower": round(fare_lower, 4),
        "fare_upper": round(fare_upper, 4),
    }
    return iqr_filtered, audit


def aggregate_month_stats(clean_df: DataFrame, year_month: str, days_in_month: int) -> Tuple[DataFrame, DataFrame]:
    """Computes additive per-zone monthly stats and 24-hour pickup counts."""
    dow = F.dayofweek("pickup_at")  # 1=Sun, 2=Mon, ..., 6=Fri, 7=Sat
    hr = F.hour("pickup_at")

    # Mon-Fri 07:00-10:00 (hours 7, 8, 9) and 16:00-19:00 (hours 16, 17, 18)
    is_weekday_rush = dow.isin(2, 3, 4, 5, 6) & hr.isin(7, 8, 9, 16, 17, 18)

    # Fri-Sun nights 22:00-04:00 (Fri 22-23, Sat 00-03 & 22-23, Sun 00-03 & 22-23, Mon 00-03)
    is_late_night_wknd = (
        ((dow == 6) & (hr >= 22))
        | ((dow == 7) & ((hr < 4) | (hr >= 22)))
        | ((dow == 1) & ((hr < 4) | (hr >= 22)))
        | ((dow == 2) & (hr < 4))
    )

    tip_pct_expr = F.least((F.col("tip_amount") / F.col("fare_amount")) * 100.0, F.lit(200.0))

    pu_valid = clean_df.filter(F.col("pickup_zone_id").between(MIN_VALID_ZONE_ID, MAX_VALID_ZONE_ID))
    do_valid = clean_df.filter(F.col("dropoff_zone_id").between(MIN_VALID_ZONE_ID, MAX_VALID_ZONE_ID))

    pickup_agg = (
        pu_valid.groupBy(F.col("pickup_zone_id").alias("location_id"))
        .agg(
            F.count("*").cast("long").alias("total_pickups"),
            F.sum("trip_distance").cast("double").alias("sum_trip_distance"),
            F.sum(tip_pct_expr).cast("double").alias("sum_tip_pct"),
            F.sum(F.when(is_weekday_rush, 1).otherwise(0)).cast("long").alias("weekday_rush_pickups"),
            F.sum(F.when(is_late_night_wknd, 1).otherwise(0)).cast("long").alias("late_night_weekend_pickups"),
        )
    )

    dropoff_agg = (
        do_valid.groupBy(F.col("dropoff_zone_id").alias("location_id"))
        .agg(F.count("*").cast("long").alias("total_dropoffs"))
    )

    monthly_stats = (
        pickup_agg.join(dropoff_agg, on="location_id", how="full_outer")
        .withColumn("year_month", F.lit(year_month))
        .withColumn("days_in_month", F.lit(int(days_in_month)))
        .withColumn("total_pickups", F.coalesce(F.col("total_pickups"), F.lit(0)).cast("long"))
        .withColumn("total_dropoffs", F.coalesce(F.col("total_dropoffs"), F.lit(0)).cast("long"))
        .withColumn("sum_trip_distance", F.coalesce(F.col("sum_trip_distance"), F.lit(0.0)).cast("double"))
        .withColumn("sum_tip_pct", F.coalesce(F.col("sum_tip_pct"), F.lit(0.0)).cast("double"))
        .withColumn("weekday_rush_pickups", F.coalesce(F.col("weekday_rush_pickups"), F.lit(0)).cast("long"))
        .withColumn("late_night_weekend_pickups", F.coalesce(F.col("late_night_weekend_pickups"), F.lit(0)).cast("long"))
        .select(
            "year_month",
            "days_in_month",
            "location_id",
            "total_pickups",
            "total_dropoffs",
            "sum_trip_distance",
            "sum_tip_pct",
            "weekday_rush_pickups",
            "late_night_weekend_pickups",
        )
    )

    hourly_agg = (
        pu_valid.groupBy(F.col("pickup_zone_id").alias("location_id"), hr.alias("hour_of_day"))
        .agg(F.count("*").cast("long").alias("pickups"))
        .withColumn("year_month", F.lit(year_month))
        .select("year_month", "location_id", "hour_of_day", "pickups")
    )

    return monthly_stats, hourly_agg


def load_zone_metadata() -> pd.DataFrame:
    """Loads clean zone metadata (location_id, borough, zone_name, service_zone) without lat/lon."""
    dim_zone_path = GOLD_DIR / "powerbi" / "dim_taxi_zone.parquet"
    if dim_zone_path.exists():
        df = pd.read_parquet(dim_zone_path, columns=["location_id", "borough", "zone_name", "service_zone"])
        return df[df["location_id"].between(MIN_VALID_ZONE_ID, MAX_VALID_ZONE_ID)].copy()

    lookup_path = METADATA_DIR / "taxi_zone_lookup.csv"
    if not lookup_path.exists():
        raise FileNotFoundError(f"Missing taxi zone lookup at {lookup_path}")

    df = pd.read_csv(lookup_path)
    df["location_id"] = df["LocationID"].astype(int)
    df["borough"] = df["Borough"].fillna("Unknown")
    df["zone_name"] = df["Zone"].fillna("Unknown")
    df["service_zone"] = df["service_zone"].fillna("Unknown")
    dup_mask = df.duplicated(subset=["zone_name"], keep=False)
    df.loc[dup_mask, "zone_name"] = df.loc[dup_mask, "zone_name"] + " (#" + df.loc[dup_mask, "location_id"].astype(str) + ")"
    df = df[df["location_id"].between(MIN_VALID_ZONE_ID, MAX_VALID_ZONE_ID)]
    return df[["location_id", "borough", "zone_name", "service_zone"]].copy()


def build_multi_period_features(monthly_stats_pdf: pd.DataFrame, zone_meta_pdf: pd.DataFrame) -> pd.DataFrame:
    """Rolls up additive monthly zone statistics into 17 multi-period 6-feature Function Vectors."""
    available_months = set(monthly_stats_pdf["year_month"].unique())
    period_frames: List[pd.DataFrame] = []

    for period_label, period_type, months_list in PERIOD_DEFINITIONS:
        active_months = [m for m in months_list if m in available_months]
        if not active_months:
            continue
        if period_type in ("full_year", "quarter") and len(active_months) < len(months_list):
            # Only create Full Year / Quarter rollups if all constituent months are present
            continue

        subset = monthly_stats_pdf[monthly_stats_pdf["year_month"].isin(active_months)]
        total_days = int(subset[["year_month", "days_in_month"]].drop_duplicates()["days_in_month"].sum())

        grouped = (
            subset.groupby("location_id", as_index=False)
            .agg(
                total_pickups=("total_pickups", "sum"),
                total_dropoffs=("total_dropoffs", "sum"),
                sum_trip_distance=("sum_trip_distance", "sum"),
                sum_tip_pct=("sum_tip_pct", "sum"),
                weekday_rush_pickups=("weekday_rush_pickups", "sum"),
                late_night_weekend_pickups=("late_night_weekend_pickups", "sum"),
            )
        )
        grouped = grouped[grouped["total_pickups"] > 0].copy()

        grouped["time_period"] = period_label
        grouped["period_type"] = period_type
        grouped["total_days"] = total_days
        grouped["avg_daily_pickups"] = grouped["total_pickups"] / float(total_days)
        grouped["pickup_dropoff_ratio"] = grouped["total_pickups"] / grouped["total_dropoffs"].clip(lower=1)
        grouped["avg_trip_distance"] = grouped["sum_trip_distance"] / grouped["total_pickups"]
        grouped["avg_tip_pct"] = grouped["sum_tip_pct"] / grouped["total_pickups"]
        grouped["weekday_rush_share"] = (grouped["weekday_rush_pickups"] / grouped["total_pickups"]) * 100.0
        grouped["late_night_weekend_share"] = (
            grouped["late_night_weekend_pickups"] / grouped["total_pickups"]
        ) * 100.0

        merged = grouped.merge(zone_meta_pdf, on="location_id", how="left")
        merged["borough"] = merged["borough"].fillna("Unknown")
        merged["zone_name"] = merged["zone_name"].fillna("Zone " + merged["location_id"].astype(str))
        merged["service_zone"] = merged["service_zone"].fillna("Unknown")

        cols = [
            "time_period",
            "period_type",
            "total_days",
            "location_id",
            "borough",
            "zone_name",
            "service_zone",
            "total_pickups",
            "total_dropoffs",
            "avg_daily_pickups",
            "pickup_dropoff_ratio",
            "avg_trip_distance",
            "avg_tip_pct",
            "weekday_rush_share",
            "late_night_weekend_share",
        ]
        period_frames.append(merged[cols])

    if not period_frames:
        raise RuntimeError("No period feature frames were constructed from monthly stats.")
    result = pd.concat(period_frames, ignore_index=True)
    return result


def run_feature_pipeline(target_months: List[str], fleets: List[str]) -> None:
    """Executes PySpark feature ETL across all target months and writes Gold clustering inputs."""
    t_start = time.time()
    CLUSTER_GOLD_DIR.mkdir(parents=True, exist_ok=True)
    spark = get_spark_session()

    monthly_stats_rows: List[Dict] = []
    hourly_rows: List[Dict] = []
    audits: List[Dict] = []

    try:
        for idx, ym in enumerate(target_months, 1):
            t_mo = time.time()
            logger.info(f"[{idx}/{len(target_months)}] Processing Bronze -> Cluster Features for {ym}...")
            raw_df = load_month_raw_trips(spark, ym, fleets)
            clean_df, audit = clean_and_iqr_filter(raw_df, ym)
            m_stats, m_hourly = aggregate_month_stats(clean_df, ym, audit["days_in_month"])

            # Collect small (~263 row & ~6,300 row) monthly outputs directly as dicts
            monthly_stats_rows.extend(r.asDict() for r in m_stats.collect())
            hourly_rows.extend(r.asDict() for r in m_hourly.collect())

            audit["elapsed_seconds"] = round(time.time() - t_mo, 2)
            audits.append(audit)
            logger.info(
                f"[{ym}] Raw={audit['raw_rows']:,} | PostIQR={audit['post_iqr_rows']:,} "
                f"({audit['retention_pct']}%) | Dist<= {audit['dist_upper']}mi | Fare<= ${audit['fare_upper']} "
                f"| ExtremeTips(>200%)={audit['extreme_tip_rows_gt_200pct']:,} | {audit['elapsed_seconds']}s"
            )
    finally:
        spark.stop()

    monthly_pdf = pd.DataFrame(monthly_stats_rows)
    stats_path = CLUSTER_GOLD_DIR / "monthly_zone_stats.parquet"
    monthly_pdf.to_parquet(stats_path, index=False)
    logger.info(f"Saved monthly_zone_stats ({len(monthly_pdf):,} rows): {stats_path}")

    hourly_pdf = pd.DataFrame(hourly_rows)
    hourly_path = CLUSTER_GOLD_DIR / "monthly_zone_hourly.parquet"
    hourly_pdf.to_parquet(hourly_path, index=False)
    logger.info(f"Saved monthly_zone_hourly ({len(hourly_pdf):,} rows): {hourly_path}")

    zone_meta_pdf = load_zone_metadata()
    features_pdf = build_multi_period_features(monthly_pdf, zone_meta_pdf)

    features_path = CLUSTER_GOLD_DIR / "gold_cluster_zone_features.parquet"
    features_pdf.to_parquet(features_path, index=False)
    logger.info(f"Saved Gold multi-period Function Vectors ({len(features_pdf):,} rows): {features_path}")

    total_elapsed = round(time.time() - t_start, 2)
    audit_payload = {
        "fleets": fleets,
        "target_months": target_months,
        "total_elapsed_seconds": total_elapsed,
        "total_raw_rows": sum(a["raw_rows"] for a in audits),
        "total_post_iqr_rows": sum(a["post_iqr_rows"] for a in audits),
        "monthly_audits": audits,
    }
    audit_path = CLUSTER_GOLD_DIR / "gold_cluster_etl_audit.json"
    with open(audit_path, "w", encoding="utf-8") as f:
        json.dump(audit_payload, f, indent=4)
    logger.info(f"Saved ETL audit JSON: {audit_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NYC TLC PySpark Zone Cluster Feature Engineering")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--year", type=str, default="2025", help="Full target year (default: 2025)")
    group.add_argument("--range", nargs=2, metavar=("START", "END"), help="Month range (YYYY-MM YYYY-MM)")
    group.add_argument("--month", type=str, help="Single target month (YYYY-MM)")
    parser.add_argument("--fleets", nargs="+", default=DEFAULT_FLEETS, help="Fleets to include")
    args = parser.parse_args()

    if args.month:
        months = [args.month]
    elif args.range:
        months = generate_month_range(args.range[0], args.range[1])
    else:
        months = generate_month_range(f"{args.year}-01", f"{args.year}-12")

    run_feature_pipeline(months, args.fleets)
