# NYC TLC Big Data Lakehouse & BI Analytics Platform

An end-to-end **Big Data Engineering & Business Intelligence** platform built on **Apache Spark (PySpark)**, **scikit-learn**, **Apache Parquet**, **DuckDB**, and **Microsoft Power BI**, implementing a **Medallion Lakehouse Architecture** over **21 consecutive months (`Jan 2025 – Sep 2026`)** of New York City Taxi & Limousine Commission (NYC TLC) trip records and GIS spatial boundaries.

---

## 1. Lakehouse & Dashboard Architecture

The repository mirrors its **4 BI analytical pages** directly across both `src/` (PySpark ETL & ML pipelines) and `dashboards/` (Power BI deliverables):

```mermaid
flowchart TD
    subgraph Sources ["1. Data Sources (NYC TLC CloudFront CDN)"]
        CDN["Monthly Trip Parquet<br/>(yellow, green, fhv, fhvhv)"]
        GIS_CDN["GIS Spatial Reference<br/>(taxi_zone_lookup.csv & taxi_zones.shp)"]
    end

    subgraph Bronze ["2. Bronze Layer (data/bronze/)"]
        CDN --> Ingest["src/etl/ingestion.py<br/>(Streaming HTTP + SHA-256 Manifests)"]
        GIS_CDN --> Ingest
        Ingest --> BronzeFiles["data/bronze/{fleet}/{YYYY-MM}/<br/>• Raw Parquet + ingest_manifest.json"]
        Ingest --> GISMeta["data/metadata/taxi_zones/<br/>• taxi_zone_lookup.csv + taxi_zones.shp"]
    end

    subgraph Silver ["3. Silver Layer (data/silver/trips/)"]
        BronzeFiles --> SparkClean["src/etl/spark_cleaner.py<br/>(Schema Harmonization & Quality Gates)"]
        SparkClean --> SilverParquet["Partitioned Clean Parquet<br/>year=YYYY / month=MM / fleet_type=FLEET<br/>• 28 Unified Columns + Dual Units (mi/km)<br/>• Quality Audits: quality_audit_{YYYY-MM}.json"]
    end

    subgraph Gold ["4. Gold Marts & ML Pipelines (data/gold/)"]
        BronzeFiles --> ClusterETL["src/cluster/spark_cluster_marts.py<br/>(1.5xIQR + 6-Feature Function Vectors)"]
        ClusterETL --> ClusterML["src/cluster/cluster_model.py<br/>(StandardScaler + K-Means K=4 + DBSCAN)"]
        ClusterML --> GoldCluster["data/gold/clustering/<br/>• Star Schema Parquets (14 files)"]

        SilverParquet --> GeoMarts["src/geographic/spark_geo_marts.py<br/>(PySpark GIS Star Schema)"]
        GISMeta --> GeoPrep["src/geographic/prepare_geo_assets.py<br/>(EPSG:2263 -> EPSG:4326 + cluster_id)"]
        GeoPrep --> GoldPBI["data/gold/powerbi/<br/>• dim_taxi_zone (enriched w/ cluster_id)<br/>• gold_geo_zone_activity & OD matrix"]
        GeoMarts --> GoldPBI

        SilverParquet --> HistMarts["src/historical/ (Page 1 Planned)"]
        GoldPBI --> FcstML["src/forecast/q4_demand_forecast.py<br/>(Seasonal + Ridge Ensemble & Little's Law)"]
        FcstML --> GoldFcst["data/gold/powerbi/<br/>• gold_q4_* (4 Parquets + summary JSON)"]
    end

    subgraph BI ["5. Unified Power BI Serving Suite (dashboards/unified/)"]
        GoldPBI --> Unified["NYC_TLC_Dashboard.pbip (14 Pages)<br/>• 01 Project Hub<br/>• 02-05 Historical Overview (3.1)<br/>• 06-08 Geographic Analysis (3.2)"]
        GoldCluster --> Unified["NYC_TLC_Dashboard.pbip (14 Pages)<br/>• 09-11 Zone Cluster Outlook (3.3)<br/>• 12-13 Q4 Demand Forecast (3.4)"]
        GoldFcst --> Unified
    end
```

### Layer Details
1. **Bronze Layer (`data/bronze/`):** Immutable raw Parquet files streamed directly from NYC TLC CloudFront servers with on-the-fly **SHA-256** verification recorded in `ingest_manifest.json`.
2. **Silver Layer (`data/silver/trips/`):** Harmonizes all fleets into a unified relational schema with engineered metric features (`trip_distance_km`, `speed_kmh`, `trip_duration_minutes`, `wait_time_minutes`), enforcing boundary & logic Quality Gates (`0.5 min <= duration <= 12 hours`, `speed <= 100 mph`, non-negative fares/tips/wait times, `UNKNOWN_ZONE_ID = 264`), partitioned by `(year, month, fleet_type)`.
3. **Gold Layer (`data/gold/`):** Pre-aggregated, compact Star Schema Parquet marts eliminating Spark JVM startup inside BI tools:
   - `data/gold/powerbi/` — GIS boundaries (`GeoJSON`, `TopoJSON`), `dim_taxi_zone.parquet` (enriched with Full Year 2025 `cluster_id`), `dim_calendar`, `dim_fleet`, `dim_day_type`, `dim_time_bucket`, `gold_geo_zone_activity`, `gold_geo_od_matrix`, plus the 4 Q4 Forecast marts (`gold_q4_zone_forecast`, `gold_q4_model_validation`, `gold_q4_shift_capacity`, `gold_q4_zone_risk_action`) and `q4_forecast_summary.json`.
   - `data/gold/clustering/` — 14 compact Star Schema Parquets powering **Zone Cluster Outlook** (`gold_cluster_zone_assignments`, `gold_cluster_centroids`, `gold_cluster_profile_long`, `gold_cluster_kpis`, `gold_cluster_elbow`, `gold_cluster_hourly_profile`, and 5 dimension tables).

---

## 2. Mirrored Repository Structure

```text
NYC_TLC/
├── dashboards/                         # BI Deliverables
│   ├── unified/                        # Unified 4-Module Power BI Project (Recommended Entry Point)
│   │   ├── NYC_TLC_Dashboard.pbip      # 14-page unified workbook (Hub + 3.1 + 3.2 + 3.3 + 3.4)
│   │   ├── NYC_TLC_Dashboard.Report/
│   │   ├── NYC_TLC_Dashboard.SemanticModel/
│   │   ├── setup_local_paths.bat       # Windows 1-click local Parquet path configurator
│   │   ├── setup_local_paths.py        # Cross-platform local Parquet path configurator
│   │   └── README.md                   # Detailed PBIP setup & MAX_PATH notes
│   ├── historical/                     # Standalone Page 1 artifacts (if present)
│   ├── geographic/                     # Standalone Page 2 backup (.pbix)
│   │   └── NYC_TLC_Geographic_Backup_v1.pbix
│   ├── cluster/                        # Standalone Page 3: Zone Cluster Outlook (.pbip)
│   └── forecast/                       # Standalone Page 4: Q4 Demand Forecast (.pbix / .pbip)
├── data/
│   ├── bronze/                         # Raw Parquet + ingest_manifest.json (gitignored)
│   ├── silver/                         # Partitioned Silver Parquet + quality_audit_*.json (gitignored)
│   ├── gold/
│   │   ├── unified/                    # Unified Gold Star Schema Parquets (< 50 MB each)
│   │   │   ├── od_parts/               # 4 ZSTD-compressed OD Matrix parts (auto-combined in Power BI)
│   │   │   └── clustering/             # Unified Cluster Star Schema Parquets
│   │   ├── clustering/                 # Zone Cluster Outlook Star Schema Parquets
│   │   ├── powerbi/                    # Geographic & Forecast Gold Parquets + GeoJSON/TopoJSON
│   │   └── sample_zone_daily_metrics.parquet/
│   └── metadata/taxi_zones/            # Official TLC lookup CSV & GIS shapefiles
├── logs/                               # Centralized pipeline execution logs
├── src/                                # Modular ETL, ML & BI Generation Pipelines
│   ├── config.py                       # Paths, CDN URLs, fleet schema mappings, thresholds, Spark config
│   ├── etl/                            # Shared Medallion Lakehouse ETL
│   │   ├── ingestion.py                # Bronze streaming downloader + SHA-256 + GIS unzip
│   │   ├── spark_cleaner.py            # Silver PySpark harmonization & Quality Gates
│   │   └── spark_gold_marts.py         # Base Gold daily zone aggregation template
│   ├── historical/                     # Page 1 Historical Overview marts (scaffold)
│   ├── geographic/                     # Page 2 Geographic Analysis GIS & Gold marts
│   │   ├── prepare_geo_assets.py       # Shapefile -> GeoJSON, TopoJSON & dim_taxi_zone.parquet
│   │   └── spark_geo_marts.py          # PySpark Star Schema builder (Zone Activity & OD Matrix)
│   ├── cluster/                        # Page 3 Zone Cluster Outlook ETL, ML & PBIP
│   │   ├── spark_cluster_marts.py      # PySpark 6-feature Function Vectors + 1.5xIQR filtering
│   │   ├── cluster_model.py            # StandardScaler, K-Means (K=4), DBSCAN & dim_taxi_zone enrichment
│   │   └── build_pbip.py               # Power BI Project (.pbip + TMDL + PBIR) generator
│   └── forecast/                       # Page 4 Q4 Demand Forecast ML & PBIP
│       ├── q4_demand_forecast.py       # Seasonal + Ridge Ensemble, Little's Law & Risk Matrix
│       └── build_powerbi_q4_project.py # 3-tab Power BI Project (.pbip + TMDL + PBIR) generator
├── requirements.txt
└── run_pipeline.py                     # CLI orchestrator for Bronze -> Silver -> Base Gold
```

---

## 3. Environment Setup & Prerequisites

- **OS:** Windows, macOS, or Linux (`winutils.exe` and `hadoop.dll` auto-bootstrap into `tools/hadoop/bin/` on Windows)
- **Python:** `3.10`–`3.13`
- **Java:** `JDK / JRE 17, 21, or 25` (required for PySpark)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Optional (only needed when regenerating GIS GeoJSON/TopoJSON from shapefiles):
pip install geopandas topojson
```

---

## 4. Pipeline Execution Guide

### Master Orchestrator (`run_pipeline.py`)
```bash
# Single month (Bronze -> Silver -> Base Gold)
python run_pipeline.py --month 2025-01

# Full Year 2025 Silver build (using existing Bronze downloads)
python run_pipeline.py --year 2025 --fleets yellow green fhvhv --skip-ingest --skip-gold

# Multi-month range with clean rebuild
python run_pipeline.py --range 2025-01 2025-04 --clean-all
```

### Standalone Module Execution
```bash
# 1. Shared Core ETL
python -m src.etl.ingestion --month 2025-01 --fleets yellow green fhvhv
python -m src.etl.spark_cleaner --month 2025-01 --fleets yellow green fhvhv
python -m src.etl.spark_gold_marts --month all

# 2. Geographic Analysis (Page 2)
python -m src.geographic.prepare_geo_assets
python -m src.geographic.spark_geo_marts --month all --min-od-trips 5

# 3. Zone Cluster Outlook (Page 3)
python -m src.cluster.spark_cluster_marts --year 2025 --fleets yellow green fhvhv
python -m src.cluster.cluster_model
python -m src.cluster.build_pbip

# 4. Q4 Demand Forecast (Page 4)
python -m src.forecast.q4_demand_forecast
python -m src.forecast.build_powerbi_q4_project --verify
```

---

## 5. Verified Full-Year 2025 Lakehouse Benchmarks

### Silver Layer (`yellow`, `green`, `fhvhv` — `2025-01` to `2025-12`)
Processed across **36** partitioned Hive folders (`10.58 GB` Parquet on disk) with audit logs in `data/silver/quality_audit_2025-*.json`:

| Metric | Value |
| :--- | :---: |
| **Raw Bronze Trips (`2025-01`–`2025-12`)** | **292,903,661** |
| **Clean Silver Trips Retained** | **285,374,975** |
| **Overall Retention Rate** | **97.43%** |
| `fhvhv` (Uber / Lyft) Clean Trips | 240,746,886 |
| `yellow` (Medallion Taxi) Clean Trips | 44,072,501 |
| `green` (Boro Taxi) Clean Trips | 555,588 |

### Behavioral Zone Clustering (`Full Year 2025` — 261 Active Zones, `259,755,526` Post-`1.5 × IQR` Trips)

| Cluster | Zone Group | Zones | Pickup Share | Avg Daily Pickups | Avg Distance (mi) | Avg Tip % | Weekday Rush % | Weekend Night % |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`C0`** | **Airports & Long-Haul** | 28 | 3.05% | 802.8 | 4.64 | 5.59% | 20.40% | 9.81% |
| **`C1`** | **High-Demand Core** | 31 | 28.18% | 6,468.3 | 2.89 | 11.15% | 24.56% | 8.21% |
| **`C2`** | **Nightlife & Entertainment** | 32 | 22.32% | 4,963.1 | 3.41 | 5.57% | 18.36% | 16.44% |
| **`C3`** | **Residential & Outer Boroughs** | 170 | 46.44% | 1,955.1 | 3.62 | 3.16% | 26.50% | 8.14% |

- **K-Means (`K = 4`):** Silhouette Score = `0.3753`, Within-Cluster SSE = `785.31` (minimum cluster size across all 17 periods = `17` zones).
- **DBSCAN (`eps = 1.30, min_samples = 5`):** `2` dense clusters + `29` extreme-hub/outlier zones (`OUT`), Non-Noise Silhouette = `0.4417`.
- **Cross-Page Enrichment:** [dim_taxi_zone.parquet](data/gold/powerbi/dim_taxi_zone.parquet) (`265` rows) is enriched with `cluster_id`, `cluster_group`, and `cluster_label` (`C0=28`, `C1=31`, `C2=32`, `C3=170`, `Unassigned=4`).

### Q4 Demand Forecast (`Oct – Dec 2025` Blind Holdout — 263 Geographic Zones)

Trained strictly on `Jan – Sep 2025` actuals with zero leakage of `Oct – Dec 2025` actuals:

| Model | Type | MAE (trips/zone-mo) | WAPE (%) | RMSE | Bias (%) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `Baseline: Last-Month Naive` | Benchmark | `8,818.1` | `9.12%` | `12,616.7` | `-7.76%` |
| `Baseline: 3-Month Moving Avg` | Benchmark | `9,607.0` | `9.94%` | `15,914.6` | `-9.02%` |
| `Panel Ridge ML (Calendar)` | ML Model | `9,043.9` | `9.36%` | `16,176.9` | `-7.68%` |
| `Non-Summer Day-Type Seasonal` | Statistical | `6,276.7` | `6.49%` | `9,722.6` | `-4.85%` |
| **`Hybrid Ensemble (Champion)`** | **CV-Tuned Champion** | **`6,276.7`** | **`6.49%`** | **`9,722.6`** | **`-4.85%`** |

- **Error Reduction:** **`-28.8%` MAE** vs. Last-Month Naive and **`-34.7%` MAE** vs. 3-Month Moving Avg.
- **Q4 Projections & Reconciliation:** `77,869,095` P50 Q4 trips (`0.00000%` max cross-table diff, `PASS`), `$1.947B` projected Q4 gross revenue, and `$37.68M` projected 2025 Manhattan CBD Congestion Relief Zone fees.

---

## 6. Unified Power BI Dashboard Guide (`dashboards/unified/NYC_TLC_Dashboard.pbip`)

All **4 analytical modules** of Group 6 are unified inside **one single Power BI Project (`dashboards/unified/NYC_TLC_Dashboard.pbip`)** containing **14 pages** (`01–13` visible + hidden `TT_Forecast_Zone` tooltip), **467 visuals**, **36 tables**, and **36 relationships**, backed by the **21-month unified window (`2025-01` → `2026-09`)** for Sections `3.1–3.3` and **`Jan–Sep 2025` Train → `Q4 2025` Holdout** for Section `3.4`:

| Module | Pages | Scope & Key Capabilities |
| :--- | :---: | :--- |
| **Project Hub** | `01` | Executive landing page, live system pulse, and 4-module launcher |
| **3.1 Historical Overview** | `02–05` | Demand Story, Drivers & Calendar Paradox, Silver Data Reliability (`97.87%`), Single-Fleet Playbook |
| **3.2 Geographic Analysis** | `06–08` | Geo Demand & Fleet, Net Flow & OD Matrix (`6.80M` corridor rows), Traffic Congestion & 2025 CBD Fees |
| **3.3 Zone Cluster Outlook** | `09–11` | Spatial Segmentation (`K-Means K=4` & `DBSCAN`), Cluster Profiles & Fleet Ops, Validation & 24h Rhythm |
| **3.4 Q4 Demand Forecast** | `12–13` | Q4 Demand Forecast (`P10/P50/P90`) & 5-Model Holdout Validation (`WAPE = 6.49%`), Fleet Capacity, Risk & What-If Shock |

### How to Run the Unified Dashboard on Another Computer (3 Steps)

All Gold Parquet datasets in `data/gold/unified/` are already committed under GitHub's size limit (every file is `< 50 MB`; the large OD table is ZSTD-compressed into **4 parts** inside `data/gold/unified/od_parts/` and automatically recombined in Power BI via `Table.Combine` with zero data loss):

1. **Pull the latest repository:**
   ```bash
   git pull origin main
   ```
2. **Configure local Parquet paths (one-time setup after clone/pull):**
   - **Windows:** Double-click **`dashboards/unified/setup_local_paths.bat`**
   - **Or via terminal:**
     ```bash
     python dashboards/unified/setup_local_paths.py
     ```
     This updates `pGoldFolderPath` $\to$ `<repo>\data\gold\unified` and `pClusterGoldFolderPath` $\to$ `<repo>\data\gold\unified\clustering` automatically.
   - *(Manual fallback in Power BI Desktop:* **Home → Transform data → Edit parameters** → set `pGoldFolderPath` and `pClusterGoldFolderPath` without a trailing `\` → **Close & Apply**.)
3. **Open & Refresh in Power BI Desktop:**
   - Open **`dashboards/unified/NYC_TLC_Dashboard.pbip`** in **Microsoft Power BI Desktop** (version supporting PBIR/TMDL).
   - Click **Home → Refresh** to load all tables from `data/gold/unified/` (first refresh takes ~`40–60` seconds due to the `6.8M`-row OD matrix).
   - *(Optional)* Click **File → Save as → `.pbix`** to export a standalone workbook with embedded data.

> [!NOTE]
> **Windows `MAX_PATH` Tip:** If opening `.pbip` displays a blank `Untitled` page (caused by a long custom visual filename exceeding Windows' 260-character path limit), clone the repo closer to the drive root (e.g., `D:\NYC_TLC`) or map a short virtual drive before opening:
> ```cmd
> subst Y: "<repo-path>\dashboards\unified"
> ```
> Then open `Y:\NYC_TLC_Dashboard.pbip`. Do **not** commit `**/.pbi/cache.abf` or `**/.pbi/localSettings.json` (already excluded in `.gitignore`). For additional notes, see [`dashboards/unified/README.md`](dashboards/unified/README.md).

---

## 7. Quick DuckDB Inspection Example

Dashboards and ad-hoc checks query Gold or Silver Parquets directly in milliseconds via **DuckDB**:

```python
import duckdb

df = duckdb.sql("""
    SELECT z.cluster_id, z.cluster_group, COUNT(*) AS trips
    FROM read_parquet('data/silver/trips/**/*.parquet', hive_partitioning=true) s
    LEFT JOIN read_parquet('data/gold/powerbi/dim_taxi_zone.parquet') z
      ON s.pickup_zone_id = z.location_id
    GROUP BY 1, 2
    ORDER BY 3 DESC
""").df()
print(df)
```
