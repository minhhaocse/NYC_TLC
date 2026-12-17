# NYC TLC Big Data Lakehouse Pipeline & Analytical Platform

An enterprise-grade, end-to-end Big Data Engineering pipeline built on **Apache Spark (PySpark)**, **DuckDB**, and **Apache Parquet**, implementing the **Medallion Lakehouse Architecture** on New York City Taxi & Limousine Commission (NYC TLC) trip records and GIS spatial datasets.

---

## 1. Lakehouse Architecture: The Medallion Paradigm

This project structures data into three progressive, decoupled layers ensuring strict Data Lineage, Schema Governance, Quality Gates, and sub-second analytical querying.

```mermaid
flowchart TD
    subgraph Ingestion ["Data Ingestion Engine"]
        CDN["Official NYC TLC CloudFront CDN"] --> Ingest["src/etl/ingestion.py<br/>(Streaming HTTP + SHA-256 Hashing)"]
        GIS_CDN["NYC GIS Shapefiles CDN"] --> Ingest
    end

    subgraph Bronze ["Bronze Layer: Raw Landing Zone"]
        Ingest --> BronzeParquet["data/bronze/{fleet}/{year-month}/<br/>• Raw Heterogeneous Parquet Files<br/>• ingest_manifest.json (Cryptographic Proof)"]
        Ingest --> GISMeta["data/metadata/taxi_zones/<br/>• taxi_zone_lookup.csv<br/>• taxi_zones.shp / dbf / prj / shx"]
    end

    subgraph Silver ["Silver Layer: Validated & Harmonized Lakehouse"]
        BronzeParquet --> SparkClean["src/etl/spark_cleaner.py<br/>(PySpark Cleaning & Quality Gates)"]
        SparkClean --> SilverParquet["data/silver/trips/<br/>year=YYYY / month=MM / fleet_type=FLEET/<br/>• 27 Unified Standard Relational Columns<br/>• Feature Engineering (km, km/h, wait time)<br/>• Enforced Quality Gates & Boundary Filters<br/>• Snappy-Compressed Partitioned Parquet"]
        SparkClean --> SilverAudit["data/silver/quality_audit_{month}.json<br/>(Retention & Anomaly Logs)"]
    end

    subgraph Gold ["Gold Layer: Analytical Business Marts"]
        SilverParquet --> SparkGold["src/etl/spark_gold_marts.py<br/>(PySpark Aggregation Engine)"]
        GISMeta --> SparkGold
        SparkGold --> GoldMarts["data/gold/<br/>• sample_zone_daily_metrics.parquet<br/>• Specialized Team BI Marts (GIS, KPIs, Demand)"]
    end

    subgraph Serving ["Serving & Business Intelligence"]
        GoldMarts --> DuckDB["DuckDB Vectorized Engine<br/>(Sub-second In-Memory Querying)"]
        DuckDB --> Dashboard1["GIS Spatial Dashboard<br/>(Kepler.gl / Deck.gl / Streamlit)"]
        DuckDB --> Dashboard2["Executive Overview Dashboard<br/>(Power BI / Streamlit)"]
        DuckDB --> Dashboard3["Demand Forecasting<br/>(Time-Series ML Models)"]
        DuckDB --> Dashboard4["Zone Segmentation<br/>(K-Means Clustering)"]
    end
```

### Layer Details:
1. **Bronze Layer (`data/bronze/`)**:
   - **Source of Truth**: Immutable raw Parquet files downloaded directly from official NYC TLC CloudFront servers.
   - **Integrity**: Streaming downloads verify cryptographic **SHA-256 checksums** on-the-fly and generate `ingest_manifest.json` for auditing.
   - **Multi-Fleet Support**: Covers all 4 regulated fleets: Yellow Medallion, Green Boro Taxi, For-Hire Vehicle (FHV), and High-Volume For-Hire Vehicle (FHVHV - Uber/Lyft).

2. **Silver Layer (`data/silver/`)**:
   - **Schema Harmonization**: Bridges heterogeneous fleet schemas (divergent column naming, differing surcharge structures) into a unified master 27-column relational schema.
   - **Feature Engineering**: Computes dual-unit distances (`miles` & `km`), velocities (`mph` & `km/h`), trip durations (`minutes`), and passenger wait times (`minutes`).
   - **Quality Gates**: Filters out corrupt records (negative fares/tips, duration anomalies $< 30$ seconds or $> 24$ hours, GPS teleportation $> 100$ mph, out-of-month dates, and invalid passenger counts).
   - **Partitioned Storage**: Partitioned by `year=YYYY / month=MM / fleet_type=FLEET` for high-throughput Partition Pruning during analytical queries.

3. **Gold Layer (`data/gold/`)**:
   - **High-Performance Aggregations**: Pre-computed multi-dimensional analytical marts joined with GIS metadata (`taxi_zone_lookup.csv`).
   - **Optimized for Dashboards**: Compressed into compact Parquet files (`coalesce(1)`), eliminating Spark JVM overhead during dashboard interactions.

---

## 2. Repository Structure & Component Guide

```text
NYC_TLC/
├── dashboards/
│   ├── README.md                    # Business context, user-needs analysis & 3-dashboard guide
│   └── NYC_TLC_Geographic.pbix      # Power BI Geographic Analysis suite (shared externally; >100 MB)
├── data/
│   ├── bronze/                      # Immutable raw Parquet and manifests
│   │   ├── yellow/YYYY-MM/          # Yellow taxi raw parquet
│   │   ├── green/YYYY-MM/           # Green boro taxi raw parquet
│   │   ├── fhv/YYYY-MM/             # Traditional For-Hire Vehicle parquet
│   │   └── fhvhv/YYYY-MM/           # Uber/Lyft high-volume parquet
│   ├── silver/
│   │   ├── trips/                   # Partitioned clean Parquet lakehouse
│   │   │   └── year=YYYY/month=MM/fleet_type=FLEET/part-*.parquet
│   │   └── quality_audit_*.json     # Monthly quality gate retention audit logs
│   ├── gold/                        # Compact aggregated marts for dashboards
│   │   ├── powerbi/                 # Star-schema Parquet marts & GIS boundaries for Power BI
│   │   │   ├── dim_calendar.parquet
│   │   │   ├── dim_day_type.parquet
│   │   │   ├── dim_fleet.parquet
│   │   │   ├── dim_taxi_zone.parquet
│   │   │   ├── dim_time_bucket.parquet
│   │   │   ├── gold_geo_zone_activity.parquet
│   │   │   ├── gold_geo_od_matrix.parquet  # Shared externally or regenerated (>100 MB)
│   │   │   ├── nyc_taxi_zones.geojson
│   │   │   └── nyc_taxi_zones.topojson
│   │   └── sample_zone_daily_metrics.parquet
│   └── metadata/taxi_zones/         # Official TLC GIS spatial reference data
│       ├── taxi_zone_lookup.csv     # Mapping: LocationID -> Borough, Zone, Service Zone
│       └── taxi_zones.*             # Shapefile GIS layers (.shp, .dbf, .prj, .shx)
├── logs/                            # Centralized process execution logs
├── src/
│   ├── config.py                    # Centralized settings, fleet schemas & thresholds
│   ├── etl/                         # Core Medallion ETL (Bronze -> Silver -> Gold)
│   │   ├── ingestion.py             # Bronze ingestion engine & GIS shapefile extraction
│   │   ├── spark_cleaner.py         # Silver PySpark cleansing, harmonization & Quality Gates
│   │   └── spark_gold_marts.py      # Gold analytical marts aggregation template
│   ├── geo/                         # GIS spatial assets & Power BI Star Schema marts
│   │   ├── prepare_geo_assets.py    # GIS shapefile -> GeoJSON, TopoJSON & dim_taxi_zone.parquet
│   │   └── spark_geo_marts.py       # PySpark Star Schema Gold marts builder for Power BI
│   └── cluster/                     # Behavioral Zone Clustering ETL & ML pipeline
│       ├── spark_cluster_marts.py   # PySpark 6-feature Function Vectors + 1.5xIQR filter
│       └── cluster_model.py         # scikit-learn K-Means (K=4) & DBSCAN clustering
├── requirements.txt                 # Pinned project dependencies
├── run_pipeline.py                  # CLI Master Orchestrator for end-to-end execution
└── README.md                        # Project documentation and team user guide
```

### Module Descriptions:
* **`src/config.py`**: Central registry defining system paths, CloudFront URLs, full schema mappings across all 4 fleets, boundary thresholds (`MAX_SPEED_MPH = 100`, `MIN_DURATION_MINUTES = 0.5`, `UNKNOWN_ZONE_ID = 264`), and Spark hardware parameters.
* **`src/etl/ingestion.py`**: Autonomous downloader with chunked streaming HTTP, retry logic, custom User-Agents, SHA-256 fingerprint generation, and automated ZIP unzipping with GIS shapefile directory flattening.
* **`src/etl/spark_cleaner.py`**: Distributed data cleaning engine. Initializes an optimized SparkSession, dynamically projects fleet columns into 27 standard columns, computes operational features, enforces rigorous Quality Gates, and writes partitioned Parquet with dynamic partition overwriting.
* **`src/etl/spark_gold_marts.py`**: Aggregation pipeline joining Silver trips with GIS spatial metadata to generate compact business marts ready for BI and machine learning.
* **`src/geo/prepare_geo_assets.py`**: Reprojects and simplifies official NYC TLC shapefiles (`EPSG:2263` $\to$ `EPSG:4326`) into `nyc_taxi_zones.geojson`, `nyc_taxi_zones.topojson`, and the 265-row `dim_taxi_zone.parquet` dimension table with metric area ($\text{km}^2$) and interior centroids.
* **`src/geo/spark_geo_marts.py`**: Aggregates the Silver Lakehouse into Power BI-ready Star Schema tables (`dim_calendar`, `dim_fleet`, `dim_day_type`, `dim_time_bucket`, `gold_geo_zone_activity`, and `gold_geo_od_matrix`) with Pickup/Dropoff conservation checks.
* **`src/cluster/spark_cluster_marts.py`**: PySpark batch feature engineering extracting 6-feature behavioral Function Vectors across 17 time periods with `1.5 × IQR` outlier filtering.
* **`src/cluster/cluster_model.py`**: scikit-learn `StandardScaler`, `KMeans(K=4)`, and `DBSCAN` segmentation exporting Gold clustering marts for DuckDB/Streamlit serving.
* **`run_pipeline.py`**: Production CLI orchestrator supporting single-month, multi-month date ranges (`--range`), whole-year execution (`--year`), step-bypassing (`--skip-ingest`), and safe lakehouse re-runs (`--clean-all`).

---

## 3. Environment Setup & Prerequisites

### Requirements:
* **Operating System**: Windows, macOS, or Linux
* **Python**: `3.10`, `3.11`, or `3.12`
* **Java**: `Java JRE / JDK 17, 21, or 23` (Required for Apache Spark)

### Installation & Virtual Environment Setup:

To isolate project dependencies and avoid polluting your global Python environment, always use a virtual environment:

1. **Clone the repository and enter the project directory:**
   ```bash
   git clone <REPOSITORY_URL>
   cd NYC_TLC
   ```

2. **Create and activate an isolated virtual environment (`.venv`):**
   * **On Windows (PowerShell):**
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   * **On macOS / Linux:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. **Install dependencies from `requirements.txt`:**
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

> [!NOTE]
> **Windows Compatibility**: On Windows machines, Apache Spark requires `winutils.exe` and `hadoop.dll` for writing Parquet files. Our pipeline includes an **automatic bootstrapper** (`ensure_windows_hadoop_env()`) that detects Windows, downloads the required micro-binaries into `tools/hadoop/bin`, and configures `HADOOP_HOME` automatically on first run. No manual setup is required!

---

## 4. Execution Guide (CLI Pipeline)

### Option A: Master Pipeline Orchestrator (`run_pipeline.py`)

Run the complete Bronze $\to$ Silver $\to$ Gold lifecycle through a single command:

```bash
# 1. Process a single target month (Default: 2025-01):
python run_pipeline.py --month 2025-01

# 2. Process a multi-month range (e.g. 4 months from January to April 2025):
python run_pipeline.py --range 2025-01 2025-04

# 3. Process an entire year:
python run_pipeline.py --year 2024

# 4. Clean and re-run Silver and Gold layers from scratch (retaining raw Bronze downloads):
python run_pipeline.py --month 2025-01 --clean-all

# 5. Skip already ingested raw data and only run Silver + Gold:
python run_pipeline.py --month 2025-01 --skip-ingest
```

### Option B: Standalone Module Execution

Each module can be independently executed, debugged, or unit-tested:

```bash
# Ingest raw Bronze Parquet and GIS Shapefiles:
python -m src.etl.ingestion --month 2025-01 --fleets yellow green fhv fhvhv

# Clean & Harmonize Silver Lakehouse:
python -m src.etl.spark_cleaner --month 2025-01 --fleets yellow green fhv fhvhv

# Aggregate Gold Analytical Marts:
# Single month:
python -m src.etl.spark_gold_marts --month 2025-01
# Or aggregate the entire multi-month Silver horizon:
python -m src.etl.spark_gold_marts --month all
```

---

## 5. Team Guide: How to Build Custom Gold Marts for Dashboards

Team members can add specialized analytical marts for their respective dashboards by adding aggregation functions to `src/etl/spark_gold_marts.py`.

### Step-by-Step Implementation Pattern:

1. Open `src/etl/spark_gold_marts.py`.
2. Define your mart aggregation function taking `silver_df` and `zone_lookup_df`.
3. Use PySpark DataFrame functions or pure Spark SQL to aggregate metrics.
4. Save the result to `GOLD_DIR / "your_mart_name.parquet"` using `.coalesce(1)`.

#### Example 1: Building a GIS Origin-Destination Mart (`gold_od_matrix.parquet`)
*Useful for Flow Maps, Trip Arcs, and Inter-borough mobility analysis:*

```python
def build_gis_od_matrix(spark: SparkSession, silver_df: DataFrame) -> Path:
    """Aggregates Origin-Destination (Pickup -> Dropoff) traffic flows for GIS mapping."""
    logger.info("Building GIS OD Matrix Mart...")

    od_matrix_df = (
        silver_df.filter("pickup_zone_id != 264 AND dropoff_zone_id != 264")
        .groupBy("pickup_zone_id", "dropoff_zone_id", "fleet_type")
        .agg(
            F.count("*").alias("trip_count"),
            F.round(F.avg("trip_distance_km"), 2).alias("avg_distance_km"),
            F.round(F.avg("trip_duration_minutes"), 2).alias("avg_duration_minutes"),
            F.round(F.avg("speed_kmh"), 2).alias("avg_speed_kmh"),
        )
        .orderBy(F.col("trip_count").desc())
    )

    output_path = GOLD_DIR / "gold_od_matrix.parquet"
    od_matrix_df.coalesce(1).write.mode("overwrite").parquet(str(output_path))
    return output_path
```

#### Example 2: Building an Hourly Demand Forecasting Mart (`gold_hourly_demand.parquet`)
*Useful for Time-Series forecasting, peak hour analysis, and fleet dispatching:*

```python
def build_hourly_demand_mart(spark: SparkSession, silver_df: DataFrame) -> Path:
    """Aggregates hourly trip counts by pickup zone for time-series forecasting models."""
    logger.info("Building Hourly Demand Mart...")

    hourly_df = (
        silver_df.withColumn("pickup_hour", F.hour("pickup_at"))
        .withColumn("pickup_date", F.to_date("pickup_at"))
        .withColumn("day_of_week", F.dayofweek("pickup_at"))
        .groupBy("pickup_date", "pickup_hour", "day_of_week", "pickup_zone_id", "fleet_type")
        .agg(
            F.count("*").alias("demand_trips"),
            F.round(F.avg("fare_amount"), 2).alias("avg_fare"),
        )
        .orderBy("pickup_date", "pickup_hour", "pickup_zone_id")
    )

    output_path = GOLD_DIR / "gold_hourly_demand.parquet"
    hourly_df.coalesce(1).write.mode("overwrite").parquet(str(output_path))
    return output_path
```

---

## 6. How to Connect Dashboards to Gold Marts

Dashboards (Streamlit, Dash, Power BI) **do not need to start Apache Spark**. Instead, they achieve sub-second queries directly over the Gold Parquet files using **DuckDB**.

### 1. In Python / Streamlit (Sub-Second Latency):
```python
import duckdb
import streamlit as st

# Query directly from Parquet into a Pandas DataFrame in ~10 milliseconds
con = duckdb.connect()
query = """
    SELECT 
        pickup_borough,
        SUM(total_trips) AS total_trips,
        ROUND(AVG(avg_speed_kmh), 2) AS avg_speed_kmh,
        ROUND(SUM(total_revenue_usd), 2) AS total_revenue
    FROM 'data/gold/sample_zone_daily_metrics.parquet'
    GROUP BY 1
    ORDER BY total_trips DESC
"""
df = con.execute(query).df()

# Display in Streamlit
st.title("NYC TLC Executive Overview")
st.dataframe(df)
st.bar_chart(data=df, x="pickup_borough", y="total_trips")
```

### 2. In Power BI:
1. Open Power BI Desktop.
2. Select **Get Data** $\to$ **Parquet**.
3. Browse and select `data/gold/sample_zone_daily_metrics.parquet`.
4. Power BI imports the aggregated table in seconds with full columnar compression.

---

## 7. Quality Gates & Verified Benchmark Results

The pipeline has been benchmarked on **4 months of full production data (January - April 2025)** spanning over **102.7 Million trips**:

| Target Month | Raw Ingested Trips | Clean Silver Trips | Filtered Anomalies | Retention Rate (%) |
| :---: | :---: | :---: | :---: | :---: |
| **2025-01** | 25,827,326 | 25,382,595 | 444,688 | **98.28%** |
| **2025-02** | 24,542,347 | 24,057,480 | 484,817 | **98.02%** |
| **2025-03** | 26,916,667 | 26,358,206 | 558,423 | **97.93%** |
| **2025-04** | 25,476,146 | 24,950,787 | 525,490 | **97.94%** |
| **TOTAL** | **102,762,486** | **100,749,068** | **2,013,418** | **98.04%** |

Full validation logs and lineage records are automatically preserved in `data/silver/quality_audit_{month}.json`.

---

## 8. Geographic Analysis Power BI Dashboard Suite (`NYC_TLC_Geographic.pbix`)

### 8.1. Overview of the 3 Interactive Dashboards

The Power BI Geographic Analysis suite (`1920 × 1080` Full HD) splits NYC TLC spatial analytics into **three focused, story-driven dashboard pages**, paired with a unified Star Schema across **263 geographic NYC Taxi Zones** (plus Zones `264` Unknown and `265` Outside of NYC) and all **4 regulated fleets**:

1. **`Geo 1 - Demand & Fleet`** *(Fleet Operations)*: Maps street-level pickup demand across all 263 zones, tracks 4 core KPIs (`Total Pickups`, `Pickups MoM (%)`, `Avg Fare`, `Avg Distance`), compares market share (`Fleet Share Donut`) and monthly trends, visualizes `Demand Rhythm` across 5 time buckets (`Weekday` vs. `Weekend`), and provides a card-scoped **Top-N Zone Ranking** (`Top 5–25` by Pickups, Revenue, Avg Speed, or Density/$\text{km}^2$).
2. **`Geo 2 - Net Flow & OD`** *(Dispatch & Rebalancing)*: Surfaces a live **Prescriptive Dispatch Advisory** banner above a diverging **Supply-Demand Net Flow Map** (`Pickups − Dropoffs`: Red = driver deficit, Gray = balanced, Blue = idle surplus), 4 supply balance KPIs (`Total Pickups`, `Total Dropoffs`, `Net Flow`, `Imbalance Ratio %`), **Top 10 Outbound Corridors** (synced with all temporal filters), and an **Inter-Borough Mobility Matrix** (`Origin → Destination`).
3. **`Geo 3 - Congestion & CBD`** *(Urban Mobility & Policy)*: Evaluates traffic bottlenecks and Manhattan's 2025 Central Business District (CBD) Congestion Relief Zone tolling via a traffic-light **Avg Speed Choropleth** (`Red < 15 km/h`, `Amber 15–25 km/h`, `Green > 25 km/h`), 4 policy KPIs (`Avg Speed`, `Avg App Wait Time`, `Total CBD Congestion Fee`, `CBD Trip Penetration %`), a **Congestion Quadrant Scatter** (`< 18 km/h` & `> 4.5 min` wait), **CBD Fee by Borough**, and **Avg Speed by Time Bucket**.

All three pages share a synchronized 5-slicer global filter bar (`Month`, `Fleet`, `Day Type`, `Time Bucket`, `Borough`), a live **`Active Filter Context Banner`**, cross-page **Drill-Through** (`Geo 1 → Geo 2`), per-page **`Reset All`** bookmarks, an interactive **`ⓘ How to Use`** guide overlay, and a hidden **`Backup_v1_Offline`** failsafe page using local `TopoJSON` Shape Maps.

> For the full Business Context, User-Needs Analysis, and Business-to-Visual Traceability Matrix, see [`dashboards/README.md`](dashboards/README.md).

---

### 8.2. Large-File Notice (GitHub 100 MB Limit) & Required Folder Layout

Because GitHub enforces a **100 MB per-file limit**, two large binary/data artifacts are **not stored in the Git repository** and must be obtained separately or regenerated locally before refreshing Power BI:

| File | Approximate Size | Why Excluded from GitHub | Target Local Path |
| :--- | :---: | :--- | :--- |
| **`NYC_TLC_Geographic.pbix`** | `~115.6 MB` | Exceeds 100 MB limit (contains imported VertiPaq snapshot) | `NYC_TLC/dashboards/NYC_TLC_Geographic.pbix` |
| **`gold_geo_od_matrix.parquet`** | `~120.6 MB` | Exceeds 100 MB limit (`3.9M+` temporal OD corridor rows) | `NYC_TLC/data/gold/powerbi/gold_geo_od_matrix.parquet` |

After setup on a new computer, your local directories must match this layout:

```text
NYC_TLC/
├── dashboards/
│   ├── README.md
│   └── NYC_TLC_Geographic.pbix                # Downloaded from external share (e.g., Google Drive / OneDrive)
└── data/
    └── gold/
        └── powerbi/
            ├── dim_calendar.parquet
            ├── dim_day_type.parquet
            ├── dim_fleet.parquet
            ├── dim_taxi_zone.parquet
            ├── dim_time_bucket.parquet
            ├── gold_geo_zone_activity.parquet
            ├── gold_geo_od_matrix.parquet     # Downloaded externally OR regenerated via PySpark
            ├── nyc_taxi_zones.geojson
            └── nyc_taxi_zones.topojson
```

---

### 8.3. How to Get the Required Data on a Different Computer

Place the shared `NYC_TLC_Geographic.pbix` file into `NYC_TLC/dashboards/`. Then choose **one** of the two options below to populate `NYC_TLC/data/gold/powerbi/`:

#### Option A: Fast Setup (Using Shared Parquet Files)
1. Download the externally shared `gold_geo_od_matrix.parquet` (and any other Parquet/GIS files missing from `data/gold/powerbi/`).
2. Copy them directly into `NYC_TLC/data/gold/powerbi/` so all **7 `.parquet` files** and **2 map files** (`.geojson`, `.topojson`) are present.

#### Option B: Full Local Regeneration via PySpark
If you do not have the shared `gold_geo_od_matrix.parquet`, regenerate the entire Gold Power BI layer from scratch:

1. **Activate your virtual environment and install dependencies** (including `geopandas` and `topojson` required for GIS shapefile export):
   ```bash
   pip install -r requirements.txt
   pip install geopandas topojson
   ```
2. **Run the Bronze $\to$ Silver Lakehouse pipeline** (downloads raw TLC Parquet & GIS shapefiles into `data/metadata/taxi_zones/` and builds clean Silver trips in `data/silver/trips/`):
   ```bash
   python run_pipeline.py --year 2025
   ```
   *(Or run a subset such as `python run_pipeline.py --range 2025-01 2025-04` for faster testing.)*
3. **Generate GIS spatial assets & `dim_taxi_zone.parquet`:**
   ```bash
   python -m src.geo.prepare_geo_assets
   ```
   This writes `dim_taxi_zone.parquet`, `nyc_taxi_zones.geojson`, and `nyc_taxi_zones.topojson` into `data/gold/powerbi/`.
4. **Build all Star Schema Gold marts for Power BI:**
   ```bash
   python -m src.geo.spark_geo_marts --month all --min-od-trips 5
   ```
   This generates `dim_calendar.parquet`, `dim_fleet.parquet`, `dim_day_type.parquet`, `dim_time_bucket.parquet`, `gold_geo_zone_activity.parquet`, and `gold_geo_od_matrix.parquet` inside `data/gold/powerbi/` and prints a reconciliation check confirming `Pickup == Dropoff?: True`.

---

### 8.4. Opening & Importing/Refreshing Data in Power BI Desktop

* **Viewing only:** Double-click `NYC_TLC/dashboards/NYC_TLC_Geographic.pbix` in **Microsoft Power BI Desktop**. Because `.pbix` embeds an imported snapshot of the tables, all pages, visuals, and DAX measures render immediately even before repointing local file paths.
* **Refreshing / re-importing local Parquet data on a new computer:** Power Query uses a single centralized parameter named **`pGoldFolderPath`** so you never have to edit individual table queries:
  1. Open `NYC_TLC/dashboards/NYC_TLC_Geographic.pbix` in **Power BI Desktop**.
  2. On the **Home** ribbon, click **Transform data** $\to$ **Edit parameters**.
  3. Set **`pGoldFolderPath`** to the **exact absolute path** of `data\gold\powerbi` on your computer — **without a trailing backslash (`\`)**, for example:
     ```text
     D:\Projects\NYC_TLC\data\gold\powerbi
     ```
  4. Click **OK**, click **Apply changes** in the yellow banner (if prompted), and click **Home** $\to$ **Refresh** to reload all 7 Parquet tables into the Star Schema.

> [!NOTE]
> **Map Connectivity & Offline Failsafe:** The 3 main story pages use **Icon Map** (`OpenStreetMap Light` tiles + public GitHub Raw URL for `nyc_taxi_zones.geojson`), which requires an active Internet connection but **no Microsoft/Azure sign-in**. If you are presenting offline without Internet access, unhide the **`Backup_v1_Offline`** page tab to use the 100% local `TopoJSON` Shape Maps.

---

## 9. Zone Cluster Outlook (`Streamlit + DuckDB + scikit-learn`)

An interactive unsupervised clustering dashboard ([dashboards/zone_cluster_outlook.py](dashboards/zone_cluster_outlook.py)) that segments NYC's 263 geographic Taxi Zones by urban function rather than physical coordinates (`lat`/`lon` excluded) across **Full Year 2025**, quarters (`Q1`–`Q4 2025`), and individual months (`2025-01`–`2025-12`).

### Pipeline Execution
1. **Build 6-Feature Behavioral Function Vectors (PySpark + `1.5 × IQR` Outlier Filtering):**
   ```bash
   python -m src.cluster.spark_cluster_marts --year 2025 --fleets yellow green fhvhv
   ```
   Generates `monthly_zone_stats.parquet`, `monthly_zone_hourly.parquet`, `gold_cluster_zone_features.parquet`, and `gold_cluster_etl_audit.json` inside `data/gold/clustering/`.
2. **Run Unsupervised Clustering & Validation (`K-Means K=4` + `DBSCAN` Benchmark):**
   ```bash
   python -m src.cluster.cluster_model
   ```
   Standardizes the 6 behavioral features (`StandardScaler`), fits `KMeans(n_clusters=4)` (`C0` Transit Hubs, `C1` Midtown Core, `C2` Late Night, `C3` Outer Suburbs) plus `DBSCAN` density benchmarking, and exports Gold marts into `data/gold/clustering/`.
3. **Launch the Interactive BI Dashboard (DuckDB Serving Layer):**
   ```bash
   streamlit run dashboards/zone_cluster_outlook.py
   ```
4. **Open or Export Power BI Desktop (`.pbip` $\to$ `.pbix`):**
   * Generate/update the Power BI Project (`NYC_TLC_Zone_Cluster.pbip` + TMDL SemanticModel + PBIR Report):
     ```bash
     python -m src.cluster.build_pbip
     ```
   * Double-click `dashboards/NYC_TLC_Zone_Cluster.pbip` in **Microsoft Power BI Desktop**.
   * If moving across computers, go to **Home** $\to$ **Transform data** $\to$ **Edit parameters** and set **`pClusterGoldFolderPath`** to your local `data\gold\clustering` path (without trailing `\`), then click **Refresh**.
   * Use **File** $\to$ **Save as** $\to$ **Power BI report (`.pbix`)** to save `dashboards/NYC_TLC_Zone_Cluster.pbix`.
