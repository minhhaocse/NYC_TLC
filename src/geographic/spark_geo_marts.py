"""PySpark GIS Gold Marts Builder for Power BI Geographic Analysis.

Generates a clean Star Schema exported as single-file Parquet datasets inside
`data/gold/powerbi/`:
1. dim_calendar.parquet          : Monthly calendar dimension with sort order.
2. dim_fleet.parquet             : Shared 4-fleet dimension with display labels.
3. gold_geo_zone_activity.parquet: Unified Pickup + Dropoff fact at grain
                                   (year_month, fleet_type, day_type, time_bucket, zone_id).
4. gold_geo_od_matrix.parquet    : Origin-Destination corridor mart at grain
                                   (year_month, fleet_type, pickup_zone_id, dropoff_zone_id)
                                   enriched with WGS84 coordinates for OD flow mapping.

All numeric averages are stored as additive sums and valid denominators so Power BI
DAX measures compute exact weighted averages across any slicer combination.
"""

import argparse
import logging
from pathlib import Path
import shutil

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from src.etl.spark_cleaner import ensure_windows_hadoop_env, get_spark_session

ensure_windows_hadoop_env()

from src.config import GOLD_DIR, LOGS_DIR, SILVER_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOGS_DIR / "spark_geo_marts.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("GeoGoldMarts")

POWERBI_GOLD_DIR = GOLD_DIR / "powerbi"


def write_single_parquet(df: DataFrame, target_file: Path) -> Path:
    """Writes a Spark DataFrame as a single compact Parquet file for Power BI Desktop."""
    POWERBI_GOLD_DIR.mkdir(parents=True, exist_ok=True)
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


def add_temporal_dimensions(df: DataFrame) -> DataFrame:
    """Adds zero-padded year_month, day_type (Weekday/Weekend), and 5-level time_bucket."""
    month_str = F.lpad(F.col("month").cast("string"), 2, "0")
    with_ym = df.withColumn(
        "year_month",
        F.concat_ws("-", F.col("year").cast("string"), month_str),
    )

    # Spark dayofweek(): 1=Sunday, 2=Monday, ..., 7=Saturday
    dow = F.dayofweek("pickup_at")
    with_day_type = with_ym.withColumn(
        "day_type",
        F.when(dow.isin(1, 7), F.lit("Weekend")).otherwise(F.lit("Weekday")),
    )

    hr = F.hour("pickup_at")
    return with_day_type.withColumn(
        "time_bucket",
        F.when((hr >= 0) & (hr <= 5), F.lit("01_Night (00-05)"))
        .when((hr >= 6) & (hr <= 9), F.lit("02_Morning Rush (06-09)"))
        .when((hr >= 10) & (hr <= 15), F.lit("03_Midday (10-15)"))
        .when((hr >= 16) & (hr <= 19), F.lit("04_Evening Rush (16-19)"))
        .otherwise(F.lit("05_Late Evening (20-23)")),
    )


def build_dim_calendar(silver_df: DataFrame) -> Path:
    """Builds monthly calendar dimension table covering all months present in Silver."""
    logger.info("Building dim_calendar.parquet...")
    month_str = F.lpad(F.col("month").cast("string"), 2, "0")
    cal_df = (
        silver_df.select(
            F.col("year").cast("int").alias("year"),
            F.col("month").cast("int").alias("month_num"),
            F.concat_ws("-", F.col("year").cast("string"), month_str).alias("year_month"),
        )
        .distinct()
        .withColumn("month_date", F.to_date(F.concat_ws("-", F.col("year_month"), F.lit("01"))))
        .withColumn("month_label", F.date_format("month_date", "MMM yyyy"))
        .withColumn("quarter", F.concat(F.lit("Q"), F.quarter("month_date"), F.lit(" "), F.col("year")))
        .withColumn("sort_order", (F.col("year") * F.lit(100)) + F.col("month_num"))
        .select("year_month", "year", "month_num", "month_label", "quarter", "sort_order")
        .orderBy("sort_order")
    )
    return write_single_parquet(cal_df, POWERBI_GOLD_DIR / "dim_calendar.parquet")


def build_dim_fleet(spark: SparkSession) -> Path:
    """Builds a clean 4-row Fleet dimension table shared across Activity and OD facts."""
    logger.info("Building dim_fleet.parquet...")
    fleet_rows = [
        ("fhvhv", "High-Volume FHV (Uber/Lyft)", 1),
        ("yellow", "Yellow Medallion Taxi", 2),
        ("fhv", "For-Hire Vehicle (FHV)", 3),
        ("green", "Green Boro Taxi", 4),
    ]
    fleet_df = spark.createDataFrame(fleet_rows, schema=["fleet_type", "fleet_label", "sort_order"])
    return write_single_parquet(fleet_df, POWERBI_GOLD_DIR / "dim_fleet.parquet")


def build_dim_day_type(spark: SparkSession) -> Path:
    """Builds a 2-row Day Type bridge dimension shared across Activity and OD facts."""
    logger.info("Building dim_day_type.parquet...")
    day_rows = [
        ("Weekday", 1),
        ("Weekend", 2),
    ]
    day_df = spark.createDataFrame(day_rows, schema=["day_type", "sort_order"])
    return write_single_parquet(day_df, POWERBI_GOLD_DIR / "dim_day_type.parquet")


def build_dim_time_bucket(spark: SparkSession) -> Path:
    """Builds a 5-row Time Bucket bridge dimension shared across Activity and OD facts."""
    logger.info("Building dim_time_bucket.parquet...")
    bucket_rows = [
        ("01_Night (00-05)", "Night (00-05)", 1),
        ("02_Morning Rush (06-09)", "Morning Rush (06-09)", 2),
        ("03_Midday (10-15)", "Midday (10-15)", 3),
        ("04_Evening Rush (16-19)", "Evening Rush (16-19)", 4),
        ("05_Late Evening (20-23)", "Late Evening (20-23)", 5),
    ]
    bucket_df = spark.createDataFrame(
        bucket_rows,
        schema=["time_bucket", "time_bucket_label", "sort_order"],
    )
    return write_single_parquet(bucket_df, POWERBI_GOLD_DIR / "dim_time_bucket.parquet")


def build_zone_activity_mart(silver_enriched: DataFrame) -> Path:
    """Aggregates unified Pickup and Dropoff metrics per (year_month, fleet_type, day_type, time_bucket, zone_id)."""
    logger.info("Building gold_geo_zone_activity.parquet...")
    keys_pu = ["year_month", "fleet_type", "day_type", "time_bucket", "pickup_zone_id"]
    keys_do = ["year_month", "fleet_type", "day_type", "time_bucket", "dropoff_zone_id"]

    pickup_agg = (
        silver_enriched.groupBy(*keys_pu)
        .agg(
            F.count("*").cast("long").alias("pickup_trips"),
            F.count("trip_distance_km").cast("long").alias("distance_valid_trips"),
            F.round(F.coalesce(F.sum("trip_distance_km"), F.lit(0.0)), 2).alias("sum_distance_km"),
            F.round(F.coalesce(F.sum("trip_duration_minutes"), F.lit(0.0)), 2).alias("sum_duration_minutes"),
            F.count("speed_kmh").cast("long").alias("speed_valid_trips"),
            F.round(F.coalesce(F.sum("speed_kmh"), F.lit(0.0)), 2).alias("sum_speed_kmh"),
            F.count("wait_time_minutes").cast("long").alias("wait_valid_trips"),
            F.round(F.coalesce(F.sum("wait_time_minutes"), F.lit(0.0)), 2).alias("sum_wait_minutes"),
            F.count("fare_amount").cast("long").alias("fare_valid_trips"),
            F.round(F.coalesce(F.sum("fare_amount"), F.lit(0.0)), 2).alias("sum_fare_usd"),
            F.round(F.coalesce(F.sum("tip_amount"), F.lit(0.0)), 2).alias("sum_tip_usd"),
            F.round(F.coalesce(F.sum("cbd_congestion_fee"), F.lit(0.0)), 2).alias("sum_cbd_fee_usd"),
            F.sum(F.when(F.coalesce(F.col("cbd_congestion_fee"), F.lit(0.0)) > 0, 1).otherwise(0))
            .cast("long")
            .alias("cbd_charged_trips"),
            F.round(F.coalesce(F.sum("total_amount"), F.lit(0.0)), 2).alias("sum_revenue_usd"),
        )
        .withColumnRenamed("pickup_zone_id", "zone_id")
    )

    dropoff_agg = (
        silver_enriched.groupBy(*keys_do)
        .agg(F.count("*").cast("long").alias("dropoff_trips"))
        .withColumnRenamed("dropoff_zone_id", "zone_id")
    )

    join_keys = ["year_month", "fleet_type", "day_type", "time_bucket", "zone_id"]
    combined = pickup_agg.join(dropoff_agg, on=join_keys, how="full_outer")

    long_zero_cols = [
        "pickup_trips",
        "dropoff_trips",
        "distance_valid_trips",
        "speed_valid_trips",
        "wait_valid_trips",
        "fare_valid_trips",
        "cbd_charged_trips",
    ]
    double_zero_cols = [
        "sum_distance_km",
        "sum_duration_minutes",
        "sum_speed_kmh",
        "sum_wait_minutes",
        "sum_fare_usd",
        "sum_tip_usd",
        "sum_cbd_fee_usd",
        "sum_revenue_usd",
    ]
    for col_name in long_zero_cols:
        combined = combined.withColumn(col_name, F.coalesce(F.col(col_name), F.lit(0).cast("long")))
    for col_name in double_zero_cols:
        combined = combined.withColumn(col_name, F.coalesce(F.col(col_name), F.lit(0.0).cast("double")))

    combined = combined.orderBy("year_month", "zone_id", "fleet_type", "day_type", "time_bucket")
    return write_single_parquet(combined, POWERBI_GOLD_DIR / "gold_geo_zone_activity.parquet")


def build_od_matrix_mart(
    spark: SparkSession,
    silver_enriched: DataFrame,
    min_od_trips: int = 1,
) -> Path:
    """Aggregates Origin-Destination flows enriched with dropoff names and WGS84 coordinates."""
    dim_zone_path = POWERBI_GOLD_DIR / "dim_taxi_zone.parquet"
    if not dim_zone_path.exists():
        raise FileNotFoundError(
            f"Missing {dim_zone_path}. Run `python -m src.geographic.prepare_geo_assets` first!"
        )

    logger.info(f"Building gold_geo_od_matrix.parquet (min_od_trips >= {min_od_trips})...")
    od_agg = (
        silver_enriched.groupBy(
            "year_month",
            "fleet_type",
            "day_type",
            "time_bucket",
            "pickup_zone_id",
            "dropoff_zone_id",
        )
        .agg(
            F.count("*").cast("long").alias("trip_count"),
            F.count("trip_distance_km").cast("long").alias("distance_valid_trips"),
            F.round(F.coalesce(F.sum("trip_distance_km"), F.lit(0.0)), 2).alias("sum_distance_km"),
            F.round(F.coalesce(F.sum("trip_duration_minutes"), F.lit(0.0)), 2).alias("sum_duration_minutes"),
            F.count("speed_kmh").cast("long").alias("speed_valid_trips"),
            F.round(F.coalesce(F.sum("speed_kmh"), F.lit(0.0)), 2).alias("sum_speed_kmh"),
            F.count("fare_amount").cast("long").alias("fare_valid_trips"),
            F.round(F.coalesce(F.sum("fare_amount"), F.lit(0.0)), 2).alias("sum_fare_usd"),
            F.round(F.coalesce(F.sum("total_amount"), F.lit(0.0)), 2).alias("sum_revenue_usd"),
        )
        .filter(F.col("trip_count") >= min_od_trips)
    )

    dim_zone_df = spark.read.parquet(str(dim_zone_path))
    pu_lookup = F.broadcast(
        dim_zone_df.select(
            F.col("location_id").alias("pu_id"),
            F.col("borough").alias("pickup_borough"),
            F.col("centroid_lat").alias("pickup_lat"),
            F.col("centroid_lon").alias("pickup_lon"),
        )
    )
    do_lookup = F.broadcast(
        dim_zone_df.select(
            F.col("location_id").alias("do_id"),
            F.col("borough").alias("dropoff_borough"),
            F.col("zone_name").alias("dropoff_zone_name"),
            F.col("centroid_lat").alias("dropoff_lat"),
            F.col("centroid_lon").alias("dropoff_lon"),
        )
    )

    od_enriched = (
        od_agg.join(pu_lookup, od_agg.pickup_zone_id == pu_lookup.pu_id, "left")
        .join(do_lookup, od_agg.dropoff_zone_id == do_lookup.do_id, "left")
        .withColumn("is_intra_borough", F.col("pickup_borough") == F.col("dropoff_borough"))
        .withColumn("is_self_loop", F.col("pickup_zone_id") == F.col("dropoff_zone_id"))
        .drop("pu_id", "do_id", "pickup_borough")
        .orderBy(F.col("year_month"), F.col("trip_count").desc())
    )

    return write_single_parquet(od_enriched, POWERBI_GOLD_DIR / "gold_geo_od_matrix.parquet")


def run_reconciliation_check(spark: SparkSession) -> None:
    """Verifies Pickup == Dropoff conservation and prints Top 5 zones as a data sanity check."""
    act_df = spark.read.parquet(str(POWERBI_GOLD_DIR / "gold_geo_zone_activity.parquet"))
    dim_df = spark.read.parquet(str(POWERBI_GOLD_DIR / "dim_taxi_zone.parquet"))
    od_df = spark.read.parquet(str(POWERBI_GOLD_DIR / "gold_geo_od_matrix.parquet"))

    totals = act_df.agg(
        F.sum("pickup_trips").alias("total_pickups"),
        F.sum("dropoff_trips").alias("total_dropoffs"),
    ).collect()[0]

    print("\n" + "=" * 75)
    print("           GIS GOLD MARTS RECONCILIATION & SANITY AUDIT           ")
    print("=" * 75)
    print(f"  - Activity Mart Rows    : {act_df.count():,}")
    print(f"  - OD Matrix Rows        : {od_df.count():,}")
    print(f"  - Total Pickups         : {totals['total_pickups']:,}")
    print(f"  - Total Dropoffs        : {totals['total_dropoffs']:,}")
    print(f"  - Pickup == Dropoff?    : {totals['total_pickups'] == totals['total_dropoffs']}")
    print("\nTop 5 Zones by Total Pickups (Verify Zone 26 is NOT wrongly #1):")
    (
        act_df.groupBy("zone_id")
        .agg(F.sum("pickup_trips").alias("pickups"))
        .join(dim_df.select("location_id", "borough", "zone_name"), F.col("zone_id") == F.col("location_id"), "left")
        .select("zone_id", "borough", "zone_name", "pickups")
        .orderBy(F.col("pickups").desc())
        .show(5, truncate=False)
    )
    print("=" * 75 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NYC TLC PySpark GIS Gold Marts for Power BI")
    parser.add_argument(
        "--month",
        type=str,
        default="all",
        help="Target month (YYYY-MM) or 'all' to aggregate all Silver partitions",
    )
    parser.add_argument(
        "--min-od-trips",
        type=int,
        default=5,
        help="Minimum trips per (month, fleet, pickup_zone, dropoff_zone) to retain in OD mart",
    )
    parser.add_argument(
        "--dims-only",
        action="store_true",
        help="Build only static bridge dimensions (dim_fleet, dim_day_type, dim_time_bucket) without rescanning Silver",
    )
    args = parser.parse_args()

    spark = get_spark_session()
    try:
        if args.dims_only:
            build_dim_fleet(spark)
            build_dim_day_type(spark)
            build_dim_time_bucket(spark)
        else:
            silver_trips_path = SILVER_DIR / "trips"
            if not silver_trips_path.exists():
                raise FileNotFoundError(f"Missing Silver data at {silver_trips_path}. Run src.etl.spark_cleaner first.")

            logger.info(f"Reading Silver Lakehouse: {silver_trips_path}")
            silver_df = spark.read.parquet(str(silver_trips_path))

            if args.month != "all":
                target_year, target_month_str = args.month.split("-")
                silver_df = silver_df.filter(
                    (F.col("year").cast("int") == int(target_year))
                    & (F.col("month").cast("int") == int(target_month_str))
                )

            silver_enriched = add_temporal_dimensions(silver_df)

            build_dim_calendar(silver_df)
            build_dim_fleet(spark)
            build_dim_day_type(spark)
            build_dim_time_bucket(spark)
            build_zone_activity_mart(silver_enriched)
            build_od_matrix_mart(spark, silver_enriched, min_od_trips=args.min_od_trips)
            run_reconciliation_check(spark)

    finally:
        spark.stop()
