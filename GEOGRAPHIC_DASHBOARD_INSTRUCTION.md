# Hướng dẫn Xây dựng Trang Dashboard **Geographic Analysis** (Power BI + PySpark GIS Gold Marts)

> **Môn học:** CO4033 — Big Data Analytics and Business Intelligence (HK 261)  
> **Hạn nộp cuối kỳ:** 23:00, ngày 20/12/2026 *(Report PDF, Presentation PDF, Video Demo 20–30 phút MP4)*  
> **Công cụ BI lựa chọn:** Microsoft Power BI Desktop *(Shape Map TopoJSON + Azure Map GeoJSON + Star Schema đọc Gold Parquet)*  
> **Phạm vi dữ liệu:** NYC TLC 4 Fleets (`yellow`, `green`, `fhv`, `fhvhv`) + `taxi_zones.shp` — đã xử lý 4 tháng (`2025-01` → `2025-04`, ~100.7 triệu chuyến sạch)

---

## Mục lục Nhanh

1. [Tổng quan, Yêu cầu Rubric & Kiến trúc Tổng thể](#1-tổng-quan-yêu-cầu-rubric--kiến-trúc-tổng-thể)
2. [Giai đoạn 1: Chuẩn bị Tài nguyên Bản đồ GIS (`src/prepare_geo_assets.py`)](#2-giai-đoạn-1-chuẩn-bị-tài-nguyên-bản-đồ-gis-srcprepare_geo_assetspy)
3. [Giai đoạn 2: Xây dựng PySpark GIS Gold Marts (`src/spark_geo_marts.py`)](#3-giai-đoạn-2-xây-dựng-pyspark-gis-gold-marts-srcspark_geo_martspy)
4. [Giai đoạn 3: Thiết lập Power BI Desktop Star Schema & Power Query](#4-giai-đoạn-3-thiết-lập-power-bi-desktop-star-schema--power-query)
5. [Giai đoạn 4 (MỐC 1 — BẮT BUỘC): 2 Tính năng Cốt lõi ③ & ④](#5-giai-đoạn-4-mốc-1--bắt-buộc-2-tính-năng-cốt-lõi--)
6. [Giai đoạn 5 (MỐC 2 — Nâng cấp 1): Bộ lọc Khung giờ, Ngày trong tuần & Kỳ thời gian](#6-giai-đoạn-5-mốc-2--nâng-cấp-1-bộ-lọc-khung-giờ-ngày-trong-tuần--kỳ-thời-gian)
7. [Giai đoạn 6 (MỐC 3 — Nâng cấp 2): Origin–Destination (OD) Flow & Top Corridors](#7-giai-đoạn-6-mốc-3--nâng-cấp-2-origindestination-od-flow--top-corridors)
8. [Giai đoạn 7 (MỐC 4 — Nâng cấp 3): Bản đồ Net Flow & Khuyến nghị Điều phối (Prescriptive BI)](#8-giai-đoạn-7-mốc-4--nâng-cấp-3-bản-đồ-net-flow--khuyến-nghị-điều-phối-prescriptive-bi)
9. [Giai đoạn 8 (MỐC 5 — Nâng cấp 4): Phân tích Ùn tắc, Vận tốc, Wait Time & Phí CBD 2025](#9-giai-đoạn-8-mốc-5--nâng-cấp-4-phân-tích-ùn-tắc-vận-tốc-wait-time--phí-cbd-2025)
10. [Giai đoạn 9: Giao diện 16:9, Bộ Theme Light/Dark JSON, Checklist Rubric & Kịch bản Demo](#10-giai-đoạn-9-giao-diện-169-bộ-theme-lightdark-json-checklist-rubric--kịch-bản-demo)

---

## 1. Tổng quan, Yêu cầu Rubric & Kiến trúc Tổng thể

### 1.1. Đối chiếu trực tiếp với Rubric (`261_CO4033...ASSESSMENT details.xlsx`)

| Hạng mục Rubric | Trọng số | Tiêu chí đạt Level 5 (8.5 – 10) | Cách trang **Geographic Analysis** giúp nhóm đạt điểm tối đa |
| :--- | :---: | :--- | :--- |
| **Big Data Storage** | **1.5 / 10** *(+ Bonus)* | Appropriate & efficient choice + **Excellent data architecture** | Dữ liệu GIS được tổng hợp sẵn ở tầng Gold dạng **Star Schema Parquet** (`dim_taxi_zone`, `dim_calendar`, `dim_fleet`, `gold_geo_zone_activity`, `gold_geo_od_matrix`). Power BI **không bao giờ quét trực tiếp 100 triệu dòng Silver**. |
| **Big Data Processing** | **1.5 / 10** *(+ Bonus)* | Successfully executed + **Excellent processing architecture** | Toàn bộ phép gom nhóm không gian-thời gian (`day_type`, `time_bucket`, ma trận OD 265×265) chạy phân tán trên **PySpark** với phép cộng dồn (additive summands) chuẩn xác cho mọi mức slicer. |
| **Business Intelligence (Dashboard)** | **3.0 / 10** | **Excellent application with > 6 features** + **appropriate dashboard with beautiful modern GUI** | Đáp ứng trọn vẹn **③ & ④ bắt buộc** ngay ở Mốc 1, sau đó nâng cấp thêm **4 lớp phân tích không gian chuyên sâu** (Time/Rush-Hour, OD Corridors, Net Flow Prescriptive Dispatch, 2025 CBD Congestion) + **Light/Dark Theme**. |
| **Report & Demo Video** | **2.5 / 10** | Đủ chi tiết (>85%), tối đa 1–3 lỗi, kèm **Comparison with alternative solutions (Bonus)**, video **20–30 phút** | Có sẵn bảng so sánh giải pháp công nghệ (Power BI vs Streamlit, Shape Map vs Azure Map, Parquet Import vs DirectQuery) và kịch bản demo 5 phút mượt mà cho trang GIS. |

### 1.2. Bản đồ 4 Trang Nhóm & Lộ trình Xây dựng Cuốn chiếu

Nhóm có 4 trang tương ứng 8 chức năng nền:
* **Trang 1 — Historical Overview:** ① Lọc kỳ & loại xe; ② So sánh MoM (tuyệt đối & %).
* **Trang 2 — Geographic Analysis *(Trang của bạn)*:**
  * **MỐC 1 (Bắt buộc hoàn thành trước):** **③** Chọn một vùng trên bản đồ xem chỉ số chi tiết vùng đó + **④** Xếp hạng Top N vùng đón trong Borough đang chọn.
  * **MỐC 2 (Nâng cấp 1):** Bộ lọc Khung giờ (`time_bucket`), Ngày thường/Cuối tuần (`day_type`), Kỳ thời gian (`year_month`) + MoM theo vùng.
  * **MỐC 3 (Nâng cấp 2):** Luồng **Origin–Destination (OD) Flow & Top 10 Corridors** (giải quyết điểm hạn chế *"không có thông tin tuyến đường"* trong `data.xlsx`).
  * **MỐC 4 (Nâng cấp 3):** Bản đồ **Mất cân bằng Cung–Cầu (`Net Flow = Pickup − Dropoff`)** + Khuyến nghị điều phối xe tự động (**Prescriptive BI**).
  * **MỐC 5 (Nâng cấp 4):** Phân tích **Ùn tắc giao thông (`speed_kmh`), Thời gian chờ app (`wait_time_minutes`) & Phí `CBD Congestion Fee 2025`**.
* **Trang 3 — Q4 Demand Forecast:** ⑤ Dự báo Q4 (tháng 10–12) theo vùng; ⑥ So sánh mô hình vs baseline + MAE.
* **Trang 4 — Zone Cluster Outlook:** ⑦ Chọn cụm xem thành viên & đường 24h; ⑧ So sánh tổng lượt đón dự báo Q4 giữa các cụm.

### 1.3. Kiến trúc Luồng dữ liệu GIS → Power BI Desktop

```mermaid
flowchart LR
    Silver["Silver Partitioned Parquet<br/>data/silver/trips/<br/>(~100.7M clean trips)"] --> SparkGeo["src/spark_geo_marts.py<br/>(PySpark Distributed Agg)"]
    Shp["data/metadata/taxi_zones/<br/>taxi_zones.shp (EPSG:2263)<br/>taxi_zone_lookup.csv"] --> PrepGeo["src/prepare_geo_assets.py<br/>(GeoPandas + TopoJSON)"]

    PrepGeo --> DimZone["dim_taxi_zone.parquet<br/>(265 zones + centroids + area_km2)"]
    PrepGeo --> Topo["nyc_taxi_zones.topojson<br/>(EPSG:4326, Shape Map)"]
    PrepGeo --> GeoJ["nyc_taxi_zones.geojson<br/>(EPSG:4326, Azure Map)"]

    SparkGeo --> DimCal["dim_calendar.parquet<br/>(Months + Sort Order)"]
    SparkGeo --> DimFleet["dim_fleet.parquet<br/>(4 Fleets + Clean Labels)"]
    SparkGeo --> FactAct["gold_geo_zone_activity.parquet<br/>(Pickup + Dropoff + Congestion)"]
    SparkGeo --> FactOD["gold_geo_od_matrix.parquet<br/>(Top OD Corridors + Lat/Lon)"]

    DimZone --> PBI["Power BI Desktop<br/>Star Schema (Import Parquet)"]
    DimCal --> PBI
    DimFleet --> PBI
    FactAct --> PBI
    FactOD --> PBI
    Topo --> PBI
    PBI --> Page["Page: Geographic Analysis<br/>(Core ③④ + 4 GIS Upgrades)"]
```

### 1.4. Kiểm tra nhanh (Pre-flight Sanity Check) trước khi bắt đầu

Vì một thành viên khác đã sửa lỗi `UNKNOWN_ZONE_ID` (từ `26` sang `264`) trong cấu hình, bạn **không cần sửa lại `src/config.py`**, nhưng **bắt buộc chạy 1 lệnh kiểm tra nhanh** dưới đây để chắc chắn tầng Silver trên máy bạn đã được chạy lại sau khi sửa bug (tránh việc ID `26 — Borough Park` vẫn bị gộp hơn 1 triệu chuyến FHV khuyết vùng):

```powershell
cd "C:\Uni\261\Big Data Analytics and Business Intelligence\NYC_TLC"
@'
import duckdb
print(duckdb.sql("SELECT pickup_zone_id, COUNT(*) AS trips FROM 'data/silver/trips/year=2025/month=01/fleet_type=fhv/*.parquet' GROUP BY 1 ORDER BY 2 DESC LIMIT 5").df())
'@ | python -
```

* **Kết quả ĐẠT:** Dòng đầu tiên (`~1.57M` chuyến FHV khuyết mã vùng) có `pickup_zone_id = 264`.
* **Nếu thấy `pickup_zone_id = 26` đứng #1 hoặc thư mục `data/silver/trips/` chưa tồn tại:** Hãy `git pull origin main` và chạy lại tầng Silver (`python run_pipeline.py --range 2025-01 2025-04 --skip-ingest --skip-gold`) trước khi chạy Giai đoạn 2.

> [!TIP]
> **Ghi chú tích hợp nhóm (cho Báo cáo & Video Demo):** Nếu trong nhóm có bạn làm trên Streamlit và bạn làm trên Power BI, tầng Gold Parquet của repo đảm bảo **cùng một nguồn chân lý (Single Source of Truth)**. Khi ghép bài để quay video 20–30 phút, nhóm hãy thống nhất bảng màu/tên chỉ số giữa hai bên và giải thích trong báo cáo rằng kiến trúc **Multi-BI Serving** chứng minh tính tách rời (decoupled) của Medallion Lakehouse — đồng thời có sẵn chất liệu so sánh trực tiếp cho điểm Bonus!

---

## 2. Giai đoạn 1: Chuẩn bị Tài nguyên Bản đồ GIS (`src/prepare_geo_assets.py`)

### 2.1. Tại sao bắt buộc phải chuyển đổi `taxi_zones.shp`?

Khi kiểm tra file `data/metadata/taxi_zones/taxi_zones.prj`, bản đồ gốc của NYC TLC đang sử dụng hệ tọa độ phẳng đơn vị **Feet**:
`NAD_1983_StatePlane_New_York_Long_Island_FIPS_3104_Feet` (**`EPSG:2263`**).

Trong khi đó:
* **Power BI Shape Map** bắt buộc file bản đồ phải là **TopoJSON** ở hệ tọa độ **WGS84 (`EPSG:4326`, kinh độ/vĩ độ)**, tên khóa khớp chính xác với cột `LocationID` trong bảng dữ liệu.
* **Power BI Azure Map / ArcGIS / Plotly / PyDeck** dùng **GeoJSON (`EPSG:4326`)** hoặc cặp tọa độ tâm vùng (`centroid_lat`, `centroid_lon`).

Script `src/prepare_geo_assets.py` sẽ đọc `taxi_zones.shp` (gồm 263 đa giác với các trường `OBJECTID`, `Shape_Leng`, `Shape_Area`, `zone`, `LocationID`, `borough`) kết hợp với `taxi_zone_lookup.csv` (265 dòng, bổ sung vùng `264 = Unknown` và `265 = Outside of NYC`, đồng thời phân tách các tên vùng trùng như `Corona (#56/#57)` và `Governor's Island (#103/#104/#105)`), rồi xuất đồng thời **3 file chuẩn** vào `data/gold/powerbi/`:
1. `nyc_taxi_zones.topojson` *(đã giản lược đa giác giữ cấu trúc topo — render siêu mượt trên Power BI Shape Map)*
2. `nyc_taxi_zones.geojson` *(dự phòng nếu muốn chuyển sang Azure Map / Deck.gl)*
3. `dim_taxi_zone.parquet` *(bảng Dimension 265 vùng hoàn chỉnh, không chứa `NULL` text, tên vùng duy nhất 100%, có sẵn `area_km2`, `centroid_lat`, `centroid_lon`, `is_airport`, `has_geometry`)*

### 2.2. Cài đặt thư viện GIS trong `.venv`

Kích hoạt môi trường ảo `.venv` tại thư mục `NYC_TLC` và cài thêm 4 thư viện xử lý không gian:

```powershell
cd "C:\Uni\261\Big Data Analytics and Business Intelligence\NYC_TLC"
.\.venv\Scripts\Activate.ps1
pip install geopandas pyproj shapely topojson
```

### 2.3. Tạo file `NYC_TLC/src/prepare_geo_assets.py`

Tạo file mới **`NYC_TLC/src/prepare_geo_assets.py`** và tự viết/nhập toàn bộ mã nguồn tiếng Anh chuẩn dưới đây:

```python
"""GIS Spatial Reference Preparation Module for Power BI Desktop.

This module:
1. Reads raw NYC TLC Taxi Zone shapefiles (EPSG:2263 StatePlane Feet) and lookup CSV.
2. Computes true zone area (km^2) in UTM Zone 18N (EPSG:32618) and representative
   interior centroids in WGS84 (EPSG:4326) for bubble/arc map overlays.
3. Reprojects and simplifies zone polygons into lightweight EPSG:4326 TopoJSON
   (for Power BI Shape Map) and GeoJSON (for Power BI Azure Map).
4. Exports a complete, clean 265-row dimension table `dim_taxi_zone.parquet`
   covering Zones 1-263 plus Zone 264 (Unknown) and Zone 265 (Outside of NYC),
   with duplicate zone names disambiguated for accurate Power BI ranking.
"""

import json
import logging
from pathlib import Path
import geopandas as gpd
import pandas as pd
import topojson as tp

from src.config import GOLD_DIR, LOGS_DIR, METADATA_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOGS_DIR / "prepare_geo_assets.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("GeoAssetsBuilder")

POWERBI_GOLD_DIR = GOLD_DIR / "powerbi"
AIRPORT_ZONE_IDS = {1, 132, 138}  # 1=Newark EWR, 132=JFK, 138=LaGuardia


def build_geo_assets(
    simplify_tolerance: float = 0.0005,
    quantization: int = 10000,
) -> None:
    """Converts NYC TLC shapefiles into Power BI-ready TopoJSON, GeoJSON, and dim_taxi_zone.parquet."""
    POWERBI_GOLD_DIR.mkdir(parents=True, exist_ok=True)

    shp_path = METADATA_DIR / "taxi_zones.shp"
    lookup_path = METADATA_DIR / "taxi_zone_lookup.csv"

    if not shp_path.exists():
        raise FileNotFoundError(f"Missing shapefile at {shp_path}. Run src.ingestion first.")
    if not lookup_path.exists():
        raise FileNotFoundError(f"Missing lookup CSV at {lookup_path}. Run src.ingestion first.")

    logger.info(f"Reading shapefile: {shp_path}")
    gdf = gpd.read_file(shp_path)
    gdf["LocationID"] = gdf["LocationID"].astype(int)

    # Dissolve defensively in case future TLC shapefile revisions split a LocationID into rows
    if gdf["LocationID"].duplicated().any():
        logger.warning("Duplicate LocationID rows detected in shapefile; dissolving geometries by LocationID.")
        gdf = gdf.dissolve(by="LocationID", as_index=False)

    # Compute accurate metric area (km^2) and interior point in UTM 18N before simplifying
    gdf_utm = gdf.to_crs(epsg=32618)
    gdf["area_km2"] = (gdf_utm.geometry.area / 1_000_000.0).round(4)

    # representative_point() is guaranteed to lie inside each polygon (safer than centroid for islands)
    rep_points_wgs84 = gpd.GeoSeries(gdf_utm.geometry.representative_point(), crs="EPSG:32618").to_crs(epsg=4326)
    gdf["centroid_lon"] = rep_points_wgs84.x.round(6)
    gdf["centroid_lat"] = rep_points_wgs84.y.round(6)

    # Reproject polygons to WGS84 (EPSG:4326) required by Power BI Shape Map & Azure Map
    gdf_wgs84 = gdf.to_crs(epsg=4326).copy()
    gdf_wgs84["geometry"] = gdf_wgs84["geometry"].simplify(
        tolerance=simplify_tolerance,
        preserve_topology=True,
    )

    # Keep lightweight properties inside map files for fast Power BI rendering
    map_gdf = gdf_wgs84[["LocationID", "borough", "zone", "geometry"]].copy()
    map_gdf = map_gdf.sort_values("LocationID").reset_index(drop=True)

    # Export GeoJSON (for Azure Map / Deck.gl / Kepler.gl)
    geojson_path = POWERBI_GOLD_DIR / "nyc_taxi_zones.geojson"
    map_gdf.to_file(geojson_path, driver="GeoJSON")
    logger.info(f"Exported GeoJSON ({len(map_gdf)} polygons): {geojson_path}")

    # Export TopoJSON (for Power BI Shape Map visual)
    topojson_path = POWERBI_GOLD_DIR / "nyc_taxi_zones.topojson"
    topo = tp.Topology(
        map_gdf,
        object_name="taxi_zones",
        prequantize=quantization,
        presimplify=False,
        toposimplify=False,
    )
    with open(topojson_path, "w", encoding="utf-8") as f:
        f.write(topo.to_json())
    logger.info(
        f"Exported TopoJSON ({topojson_path.stat().st_size / 1024:.1f} KB): {topojson_path}"
    )

    # Build complete 265-row Dim Taxi Zone table joined with lookup CSV
    lookup_df = pd.read_csv(lookup_path)
    lookup_df["LocationID"] = lookup_df["LocationID"].astype(int)

    # Sanitize NYC TLC lookup nulls (Zone 264 has NaN Zone; Zone 265 has NaN Borough)
    lookup_df["Borough"] = lookup_df["Borough"].fillna("Outside of NYC")
    lookup_df["Zone"] = lookup_df.apply(
        lambda r: "Unknown" if r["LocationID"] == 264 and pd.isna(r["Zone"]) else r["Zone"],
        axis=1,
    ).fillna("Unknown")
    lookup_df["service_zone"] = lookup_df["service_zone"].fillna("Unknown")

    # Disambiguate duplicate TLC zone names (e.g., Corona #56/#57, Governor's Island #103/#104/#105)
    dup_mask = lookup_df.duplicated(subset=["Zone"], keep=False)
    lookup_df.loc[dup_mask, "Zone"] = (
        lookup_df.loc[dup_mask, "Zone"] + " (#" + lookup_df.loc[dup_mask, "LocationID"].astype(str) + ")"
    )

    geo_attrs = gdf[["LocationID", "centroid_lat", "centroid_lon", "area_km2"]].copy()
    geo_attrs["has_geometry"] = True

    dim_zone = lookup_df.merge(geo_attrs, on="LocationID", how="left")
    dim_zone["has_geometry"] = dim_zone["has_geometry"].fillna(False).astype(bool)
    dim_zone["is_airport"] = dim_zone["LocationID"].isin(AIRPORT_ZONE_IDS)

    dim_zone = dim_zone.rename(
        columns={
            "LocationID": "location_id",
            "Borough": "borough",
            "Zone": "zone_name",
            "service_zone": "service_zone",
        }
    )[
        [
            "location_id",
            "borough",
            "zone_name",
            "service_zone",
            "centroid_lat",
            "centroid_lon",
            "area_km2",
            "is_airport",
            "has_geometry",
        ]
    ].sort_values("location_id").reset_index(drop=True)

    dim_zone_path = POWERBI_GOLD_DIR / "dim_taxi_zone.parquet"
    dim_zone.to_parquet(dim_zone_path, index=False)
    logger.info(f"Exported dim_taxi_zone ({len(dim_zone)} rows): {dim_zone_path}")

    # Verification checks
    bounds = map_gdf.total_bounds  # [minx, miny, maxx, maxy]
    with open(topojson_path, "r", encoding="utf-8") as f:
        topo_dict = json.load(f)
    topo_geoms = len(topo_dict["objects"]["taxi_zones"]["geometries"])

    print("\n" + "=" * 75)
    print("             GIS SPATIAL ASSETS VERIFICATION SUMMARY             ")
    print("=" * 75)
    print(f"  - GeoJSON Polygons      : {len(map_gdf)}")
    print(f"  - TopoJSON Geometries   : {topo_geoms}")
    print(f"  - WGS84 Bounding Box    : lon [{bounds[0]:.4f}, {bounds[2]:.4f}], lat [{bounds[1]:.4f}, {bounds[3]:.4f}]")
    print(f"  - dim_taxi_zone Rows    : {len(dim_zone)} (unique zone names: {dim_zone['zone_name'].nunique()})")
    print(f"  - Output Directory      : {POWERBI_GOLD_DIR}")
    print("=" * 75 + "\n")


if __name__ == "__main__":
    build_geo_assets()
```

### 2.4. Chạy và kiểm tra kết quả Giai đoạn 1

```powershell
python -m src.prepare_geo_assets
```

**Kết quả mong đợi:**
* `TopoJSON Geometries: 263`
* `WGS84 Bounding Box`: nằm đúng quanh New York (`lon [-74.26, -73.70]`, `lat [40.49, 40.92]`).
* `dim_taxi_zone Rows: 265 (unique zone names: 265)`.

> [!NOTE]
> **Phương án dự phòng nếu máy thiếu Visual C++ Build Tools khi cài `topojson`:** Bạn có thể chạy phần `dim_taxi_zone.parquet` + `nyc_taxi_zones.geojson`, hoặc kéo 4 file `taxi_zones.{shp,dbf,shx,prj}` lên trang web **mapshaper.org**, mở Console trên web gõ `-proj wgs84 -simplify 10% -o format=topojson`, rồi lưu thành `data/gold/powerbi/nyc_taxi_zones.topojson`.

---

## 3. Giai đoạn 2: Xây dựng PySpark GIS Gold Marts (`src/spark_geo_marts.py`)

### 3.1. Vì sao cần thiết kế Gold Mart riêng cho Power BI?

Nếu nạp thẳng `sample_zone_daily_metrics.parquet` hiện tại, bạn sẽ gặp **4 điểm nghẽn**:
1. Chưa có **Dropoff count** theo từng vùng → không tính được **Net Flow (Mất cân bằng cung-cầu)**.
2. Chưa có **ma trận OD (Origin-Destination)** → không xem được Top tuyến đường đi ra từ một vùng.
3. Chưa có chiều **`day_type` (Weekday/Weekend)**, **`time_bucket` (5 khung giờ)**, **`wait_time_minutes`** và **`cbd_congestion_fee`**.
4. Các cột `avg_*` đã chia trung bình sẵn ở ngày/vùng **không cộng lại chính xác được** trong DAX khi người dùng lọc nhiều ngày hoặc nhiều hãng xe (ví dụ trung bình cộng của 30 ngày sai khác rất lớn với trung bình có trọng số khi một ngày có 10 chuyến còn ngày khác có 10.000 chuyến).

**Giải pháp chuẩn Star Schema (Additive Summands + Shared Dimensions + Single-File Parquet):**
* Mỗi bảng Fact chỉ lưu **tổng cộng dồn (`sum_*`)** và **mẫu số hợp lệ (`*_valid_trips`)**. Khi vào DAX chỉ cần `DIVIDE(SUM(sum_*), SUM(*_valid_trips))` là cho ra **trung bình có trọng số chính xác 100%** ở mọi tổ hợp bộ lọc — đồng thời xử lý tự nhiên việc hãng **FHV truyền thống có `NULL` ở tiền cước, quãng đường và vận tốc**!
* Tích hợp sẵn helper `write_single_parquet()` chuyển file `part-00000-*.parquet` thành **1 file `.parquet` duy nhất** (ví dụ `gold_geo_zone_activity.parquet`) để Power BI `Parquet.Document(File.Contents(...))` đọc trực tiếp không bao giờ vướng file `_SUCCESS` hay `.crc`.
* Xuất thêm **`dim_fleet.parquet`** làm chiều dùng chung giữa 2 bảng Fact → bấm Slicer hãng xe một lần sẽ lọc đồng bộ **cả Bản đồ/KPI lẫn Bảng OD Corridors**.
* Bảng `gold_geo_zone_activity.parquet` gom cả **Pickup** và **Dropoff** về **1 cột khóa `zone_id` duy nhất** → Power BI chỉ cần **1 quan hệ `1 → *` duy nhất** với `dim_taxi_zone[location_id]`, tránh hoàn toàn lỗi *Ambiguous Relationship*.

### 3.2. Tạo file `NYC_TLC/src/spark_geo_marts.py`

Tạo file mới **`NYC_TLC/src/spark_geo_marts.py`** và nhập mã nguồn dưới đây:

```python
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

from src.spark_cleaner import ensure_windows_hadoop_env, get_spark_session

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
    min_od_trips: int = 5,
) -> Path:
    """Aggregates Origin-Destination flows enriched with dropoff names and WGS84 coordinates."""
    dim_zone_path = POWERBI_GOLD_DIR / "dim_taxi_zone.parquet"
    if not dim_zone_path.exists():
        raise FileNotFoundError(
            f"Missing {dim_zone_path}. Run `python -m src.prepare_geo_assets` first!"
        )

    logger.info(f"Building gold_geo_od_matrix.parquet (min_od_trips >= {min_od_trips})...")
    od_agg = (
        silver_enriched.groupBy("year_month", "fleet_type", "pickup_zone_id", "dropoff_zone_id")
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
    args = parser.parse_args()

    silver_trips_path = SILVER_DIR / "trips"
    if not silver_trips_path.exists():
        raise FileNotFoundError(f"Missing Silver data at {silver_trips_path}. Run spark_cleaner.py first.")

    spark = get_spark_session()
    try:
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
        build_zone_activity_mart(silver_enriched)
        build_od_matrix_mart(spark, silver_enriched, min_od_trips=args.min_od_trips)
        run_reconciliation_check(spark)

    finally:
        spark.stop()
```

### 3.3. Chạy Giai đoạn 2 và kiểm tra bảng đối soát

```powershell
python -m src.spark_geo_marts --month all --min-od-trips 5
```

**Dấu hiệu chạy thành công:**
* `Pickup == Dropoff?: True` (tổng lượt đón toàn thành phố khớp tuyệt đối tổng lượt trả, bằng đúng `~100,749,068` chuyến trên 4 tháng).
* Bảng **Top 5 Zones** hiển thị các đầu mối lớn như `Unknown (264)` (do FHV không báo vùng), `JFK Airport (132)`, `LaGuardia Airport (138)`, `Midtown Center (161)`, `East Village (79)` — không còn lỗi `Borough Park (26)` đứng #1.
* Toàn bộ 5 file Parquet + 2 file bản đồ xuất gọn trong `data/gold/powerbi/` (tổng dung lượng chỉ vài chục MB). *(Lưu ý: nếu muốn đẩy thư mục này lên GitHub cho nhóm dùng chung Power BI, thêm `!data/gold/powerbi/` và `!data/gold/powerbi/**` vào `.gitignore` và kiểm tra kích thước các file `< 100 MB`).*

---

## 4. Giai đoạn 3: Thiết lập Power BI Desktop Star Schema & Power Query

### 4.1. Bật tính năng Shape Map & Tạo File `.pbix`

1. Mở **Microsoft Power BI Desktop**.
2. Vào **File** → **Options and settings** → **Options** → mục **Preview features** → tích chọn **Shape map visual** → nhấn **OK** → **tắt và mở lại Power BI Desktop** để kích hoạt.
3. Lưu file mới vào `NYC_TLC/dashboards/NYC_TLC_Geographic.pbix` *(hoặc file `.pbix` chung của nhóm)*.

### 4.2. Tạo Parameter `pGoldFolderPath` (để không vỡ đường dẫn khi gửi cho nhóm)

1. Chọn **Home** → **Transform data** (mở Power Query Editor).
2. Chọn **Home** → **Manage Parameters** → **New Parameter**:
   * **Name:** `pGoldFolderPath`
   * **Type:** `Text`
   * **Suggested Values:** `Any value`
   * **Current Value:** `C:\Uni\261\Big Data Analytics and Business Intelligence\NYC_TLC\data\gold\powerbi` *(không có dấu `\` ở cuối)*
3. Nhấn **OK**. *(Sau này thành viên khác mở file chỉ cần đổi 1 chỗ ở `Edit parameters` là refresh được cả 5 bảng).*

### 4.3. Nạp 5 bảng Parquet bằng Power Query (M Language)

Trong Power Query Editor, lần lượt chọn **Home** → **New Source** → **Blank Query** → **View** → **Advanced Editor**, rồi dán từng đoạn mã M tiếng Anh bên dưới và đặt đúng tên bảng:

#### Bảng 1 — Tên Query: `dim_taxi_zone`
```powerquery
let
    Source = Parquet.Document(File.Contents(pGoldFolderPath & "\dim_taxi_zone.parquet")),
    Typed = Table.TransformColumnTypes(
        Source,
        {
            {"location_id", Int64.Type},
            {"borough", type text},
            {"zone_name", type text},
            {"service_zone", type text},
            {"centroid_lat", type number},
            {"centroid_lon", type number},
            {"area_km2", type number},
            {"is_airport", type logical},
            {"has_geometry", type logical}
        }
    )
in
    Typed
```

#### Bảng 2 — Tên Query: `dim_calendar`
```powerquery
let
    Source = Parquet.Document(File.Contents(pGoldFolderPath & "\dim_calendar.parquet")),
    Typed = Table.TransformColumnTypes(
        Source,
        {
            {"year_month", type text},
            {"year", Int64.Type},
            {"month_num", Int64.Type},
            {"month_label", type text},
            {"quarter", type text},
            {"sort_order", Int64.Type}
        }
    )
in
    Typed
```

#### Bảng 3 — Tên Query: `dim_fleet`
```powerquery
let
    Source = Parquet.Document(File.Contents(pGoldFolderPath & "\dim_fleet.parquet")),
    Typed = Table.TransformColumnTypes(
        Source,
        {
            {"fleet_type", type text},
            {"fleet_label", type text},
            {"sort_order", Int64.Type}
        }
    )
in
    Typed
```

#### Bảng 4 — Tên Query: `gold_geo_zone_activity`
```powerquery
let
    Source = Parquet.Document(File.Contents(pGoldFolderPath & "\gold_geo_zone_activity.parquet")),
    Typed = Table.TransformColumnTypes(
        Source,
        {
            {"year_month", type text},
            {"fleet_type", type text},
            {"day_type", type text},
            {"time_bucket", type text},
            {"zone_id", Int64.Type},
            {"pickup_trips", Int64.Type},
            {"dropoff_trips", Int64.Type},
            {"distance_valid_trips", Int64.Type},
            {"sum_distance_km", type number},
            {"sum_duration_minutes", type number},
            {"speed_valid_trips", Int64.Type},
            {"sum_speed_kmh", type number},
            {"wait_valid_trips", Int64.Type},
            {"sum_wait_minutes", type number},
            {"fare_valid_trips", Int64.Type},
            {"sum_fare_usd", type number},
            {"sum_tip_usd", type number},
            {"sum_cbd_fee_usd", type number},
            {"cbd_charged_trips", Int64.Type},
            {"sum_revenue_usd", type number}
        }
    )
in
    Typed
```

#### Bảng 5 — Tên Query: `gold_geo_od_matrix`
```powerquery
let
    Source = Parquet.Document(File.Contents(pGoldFolderPath & "\gold_geo_od_matrix.parquet")),
    Typed = Table.TransformColumnTypes(
        Source,
        {
            {"year_month", type text},
            {"fleet_type", type text},
            {"pickup_zone_id", Int64.Type},
            {"dropoff_zone_id", Int64.Type},
            {"trip_count", Int64.Type},
            {"distance_valid_trips", Int64.Type},
            {"sum_distance_km", type number},
            {"sum_duration_minutes", type number},
            {"speed_valid_trips", Int64.Type},
            {"sum_speed_kmh", type number},
            {"fare_valid_trips", Int64.Type},
            {"sum_fare_usd", type number},
            {"sum_revenue_usd", type number},
            {"pickup_lat", type number},
            {"pickup_lon", type number},
            {"dropoff_borough", type text},
            {"dropoff_zone_name", type text},
            {"dropoff_lat", type number},
            {"dropoff_lon", type number},
            {"is_intra_borough", type logical},
            {"is_self_loop", type logical}
        }
    )
in
    Typed
```

Nhấn **Home** → **Close & Apply** để nạp toàn bộ vào Power BI.

### 4.4. Nối Quan hệ Star Schema (Model View)

Chuyển sang tab **Model view** (biểu tượng sơ đồ bên trái) và kiểm tra đúng **6 quan hệ một-nhiều (`1 → *`)**, hướng lọc **Single**, tất cả **Active**:

```mermaid
erDiagram
    dim_taxi_zone ||--o{ gold_geo_zone_activity : "location_id -> zone_id"
    dim_taxi_zone ||--o{ gold_geo_od_matrix : "location_id -> pickup_zone_id"
    dim_calendar ||--o{ gold_geo_zone_activity : "year_month -> year_month"
    dim_calendar ||--o{ gold_geo_od_matrix : "year_month -> year_month"
    dim_fleet ||--o{ gold_geo_zone_activity : "fleet_type -> fleet_type"
    dim_fleet ||--o{ gold_geo_od_matrix : "fleet_type -> fleet_type"
```

1. `dim_taxi_zone[location_id]` (**1**) → `gold_geo_zone_activity[zone_id]` (**\***) | Cross-filter: **Single** | Active: **Yes**
2. `dim_taxi_zone[location_id]` (**1**) → `gold_geo_od_matrix[pickup_zone_id]` (**\***) | Cross-filter: **Single** | Active: **Yes**
3. `dim_calendar[year_month]` (**1**) → `gold_geo_zone_activity[year_month]` (**\***) | Cross-filter: **Single** | Active: **Yes**
4. `dim_calendar[year_month]` (**1**) → `gold_geo_od_matrix[year_month]` (**\***) | Cross-filter: **Single** | Active: **Yes**
5. `dim_fleet[fleet_type]` (**1**) → `gold_geo_zone_activity[fleet_type]` (**\***) | Cross-filter: **Single** | Active: **Yes**
6. `dim_fleet[fleet_type]` (**1**) → `gold_geo_od_matrix[fleet_type]` (**\***) | Cross-filter: **Single** | Active: **Yes**

> [!IMPORTANT]
> Tuyệt đối không tạo quan hệ trực tiếp giữa `gold_geo_zone_activity` và `gold_geo_od_matrix`, và không nối thêm `dropoff_zone_id` vào `dim_taxi_zone` (vì tên và tọa độ dropoff đã được PySpark đính kèm sẵn vào `gold_geo_od_matrix`). Thiết kế này đảm bảo **zero circular/ambiguous relationship**!

### 4.5. Chuẩn hóa Metadata Cột & Tạo Bảng `_Measures`

1. **Sắp xếp tháng & hãng xe đúng thứ tự (không xếp theo A–Z):**
   * Trong **Table view**, chọn bảng `dim_calendar` → bấm vào cột `month_label` → trên ribbon **Column tools** chọn **Sort by column** → chọn `sort_order`.
   * Chọn bảng `dim_fleet` → bấm vào cột `fleet_label` → **Sort by column** → chọn `sort_order`.
2. **Gán Data Category cho tọa độ bản đồ:**
   * Chọn bảng `dim_taxi_zone` → cột `centroid_lat` → **Data category: `Latitude`**.
   * Cột `centroid_lon` → **Data category: `Longitude`**.
   * Làm tương tự cho `pickup_lat`, `dropoff_lat` (`Latitude`) và `pickup_lon`, `dropoff_lon` (`Longitude`) trong `gold_geo_od_matrix`.
   * Đặt cột `location_id` (và `zone_id`, `pickup_zone_id`) ở **Summarization: `Don't summarize`**.
3. **Tạo bảng chứa Measures (`_Measures`):**
   * Trên ribbon **Home** → **Enter data** → đặt tên bảng `_Measures` → nhấn **Load**.
   * Sau khi tạo Measure đầu tiên ở Giai đoạn 4, ẩn cột `Column1` mặc định trong `_Measures` để bảng biến thành biểu tượng máy tính gọn gàng ở đầu danh sách Fields, và chia **Display folder** (`01_Core_KPIs`, `02_Ranking_TopN`, `03_OD_Corridors`, `04_NetFlow_Dispatch`, `05_Congestion_CBD`).

---

## 5. Giai đoạn 4 (MỐC 1 — BẮT BUỘC): 2 Tính năng Cốt lõi ③ & ④

> [!IMPORTANT]
> **Nguyên tắc thực hiện:** Hãy làm xong và kiểm thử đạt **100% Mốc 1** trước rồi mới sang các nâng cấp ở Giai đoạn 5–8. Khi hoàn thành Giai đoạn 4, bạn đã bảo đảm trọn vẹn yêu cầu bắt buộc của bảng phân công nhóm!

### 5.1. Nhóm DAX Measures cho Mốc 1 (`01_Core_KPIs` & `02_Ranking_TopN`)

Trong bảng `_Measures`, tạo lần lượt các Measure sau (đặt **Display folder** trong *Model view* để dễ quản lý):

```dax
// --- Folder: 01_Core_KPIs ---

Total Pickups =
SUM(gold_geo_zone_activity[pickup_trips])

Total Dropoffs =
SUM(gold_geo_zone_activity[dropoff_trips])

Total Revenue (USD) =
SUM(gold_geo_zone_activity[sum_revenue_usd])

Avg Fare (USD) =
DIVIDE(
    SUM(gold_geo_zone_activity[sum_fare_usd]),
    SUM(gold_geo_zone_activity[fare_valid_trips])
)

Avg Distance (km) =
DIVIDE(
    SUM(gold_geo_zone_activity[sum_distance_km]),
    SUM(gold_geo_zone_activity[distance_valid_trips])
)

Avg Duration (min) =
DIVIDE(
    SUM(gold_geo_zone_activity[sum_duration_minutes]),
    [Total Pickups]
)

Avg Speed (km/h) =
DIVIDE(
    SUM(gold_geo_zone_activity[sum_speed_kmh]),
    SUM(gold_geo_zone_activity[speed_valid_trips])
)

Pickup Density (Trips per km2) =
VAR _Pickups = [Total Pickups]
VAR _Area = SUM(dim_taxi_zone[area_km2])
RETURN
DIVIDE(_Pickups, _Area)

Selected Zone Title =
IF(
    HASONEVALUE(dim_taxi_zone[zone_name]),
    SELECTEDVALUE(dim_taxi_zone[zone_name]) & " (" & SELECTEDVALUE(dim_taxi_zone[borough]) & ")",
    "All Selected Zones (Click a zone on the map)"
)

Zone Share of Borough (%) =
VAR _CurrentPickups = [Total Pickups]
VAR _CurrentBoroughs = VALUES(dim_taxi_zone[borough])
VAR _BoroughPickups =
    CALCULATE(
        [Total Pickups],
        REMOVEFILTERS(dim_taxi_zone),
        _CurrentBoroughs
    )
RETURN
DIVIDE(_CurrentPickups, _BoroughPickups)
```

Tiếp theo, tạo **Numeric Range Parameter** cho Top N động:
* Ribbon **Modeling** → **New parameter** → **Numeric range**:
  * **Name:** `Top N Value` | **Data type:** `Whole number` | **Minimum:** `5` | **Maximum:** `25` | **Increment:** `5` | **Default:** `10` → Tích chọn *Add slicer to this page*.

Sau đó tạo 2 Measure xếp hạng trong folder `02_Ranking_TopN`:

```dax
// --- Folder: 02_Ranking_TopN ---

Zone Rank in Borough =
IF(
    ISINSCOPE(dim_taxi_zone[zone_name]) && NOT ISBLANK([Total Pickups]),
    RANKX(
        ALLSELECTED(dim_taxi_zone[zone_name]),
        [Total Pickups],
        ,
        DESC,
        DENSE
    )
)

Top N Filter Flag =
VAR _TopN = SELECTEDVALUE('Top N Value'[Top N Value], 10)
VAR _Rank = [Zone Rank in Borough]
RETURN
IF(NOT ISBLANK(_Rank) && _Rank <= _TopN, 1, 0)
```

*(Định dạng: `Total Pickups`, `Total Dropoffs` là `#,##0`; `Total Revenue (USD)` là `$#,##0`; `Avg Fare (USD)` là `$#,##0.00`; `Zone Share of Borough (%)` là `0.0%`; các số thập phân `Avg Distance/Duration/Speed` là `0.00`.)*

### 5.2. Xây dựng Tính năng ③ — Bản đồ Tương tác (Shape Map) + Zone Detail Inspector

1. **Tạo Shape Map chính (Chiếm ~55% chiều rộng bên trái trang):**
   * Chèn visual **Shape map** vào trang `Geographic Analysis`.
   * **Location:** kéo `dim_taxi_zone[location_id]`.
   * **Color saturation:** kéo `_Measures[Total Pickups]`.
   * **Filters on this visual:** kéo `dim_taxi_zone[has_geometry]` → chọn **`is True`** *(ẩn vùng `264=Unknown` và `265=Outside of NYC` khỏi shape map để không làm méo thang màu trên bản đồ; vùng 264 vẫn xem được khi chọn Borough = Unknown ở Slicer)*.
   * Vào **Format visual** → **Map settings**:
     * **Map type:** `Custom map` → chọn file **`nyc_taxi_zones.topojson`**.
     * **Projection:** `Mercator`.
     * **View Map Keys** để kiểm tra `LocationID` (`1..263`) đã khớp đúng với dữ liệu.
   * Vào **Fill colors**: chọn thang màu tuần tự (Sequential) phù hợp cả Light/Dark (ví dụ Min `#E0F2FE` → Max `#0284C7` hoặc Vàng Taxi `#F59E0B` → Đỏ `#DC2626`).

2. **Tạo Custom Hover Tooltip Page (`TT_Zone_Hover`) — tăng mạnh điểm GUI hiện đại:**
   * Tạo 1 trang mới tên `TT_Zone_Hover` → **Page information** → bật **Allow use as tooltip**; **Canvas settings** → Type: `Tooltip` (`320 × 240 px`).
   * Đặt 1 Card tiêu đề `dim_taxi_zone[zone_name]` + 4 KPI nhỏ: `Total Pickups`, `Total Dropoffs`, `Avg Speed (km/h)`, `Avg Fare (USD)`.
   * Quay lại trang `Geographic Analysis` → chọn Shape Map → **Format → General → Tooltips → Page: `TT_Zone_Hover`**. *(Nhớ ẩn tab `TT_Zone_Hover` bằng chuột phải → Hide page)*.

3. **Tạo Zone Detail Inspector Panel (Phía trên bên phải trang):**
   * **Header Banner (New Card):** hiển thị `[Selected Zone Title]` để người xem video thấy rõ mình đang soi vùng nào.
   * **5 KPI Cards gọn đẹp:** `Total Pickups`, `Avg Fare (USD)`, `Avg Distance (km)`, `Avg Duration (min)`, `Zone Share of Borough (%)`.
   * **Fleet Mix Donut Chart:** `Legend = dim_fleet[fleet_label]`, `Values = [Total Pickups]` (khi click 1 vùng trên bản đồ, lập tức thấy tỷ lệ Uber/Lyft vs Yellow/FHV/Green tại riêng vùng đó!).
   * **Monthly Trend Line Chart (ở vùng có 4 tháng):** `X-axis = dim_calendar[month_label]`, `Y-axis = [Total Pickups]`.

### 5.3. Xây dựng Tính năng ④ — Borough Slicer + Top N Ranking Bar Chart

1. **Borough Slicer:** Kéo `dim_taxi_zone[borough]` thành Slicer dạng nút ngang (**Tile / Chiclet** hoặc Dropdown), giữ Single-select hoặc Multi-select tùy demo (đặt mặc định `Manhattan`).
2. **Top N Slider:** Slicer `Top N Value` (`5` → `25`, mặc định `10`).
3. **Top N Pickup Zones Horizontal Bar Chart (Clustered bar chart — phía dưới bên phải):**
   * **Y-axis:** `dim_taxi_zone[zone_name]`.
   * **X-axis:** `_Measures[Total Pickups]`.
   * **Filters on this visual (BẮT BUỘC CẢ 2):**
     1. Kéo `_Measures[Top N Filter Flag]` → đặt **`is 1`** → **Apply filter**.
     2. Kéo `dim_taxi_zone[has_geometry]` → đặt **`is True`** → **Apply filter** *(ngăn vùng `264 - Unknown` của xe FHV chiếm ngôi #1 khi người dùng xóa lọc chọn tất cả Boroughs)*.
   * **Sort visual:** theo `Total Pickups` giảm dần (**Descending**).
   * Bật **Data labels**, thêm **Tooltip** bổ sung `Zone Rank in Borough`, `Avg Speed (km/h)`, `Pickup Density (Trips per km2)`.
4. *(Tùy chọn cộng điểm cho ④)* **Đổi tiêu chí xếp hạng Top N bằng Disconnected Table + `SWITCH`:**
   * Vì Power BI **không thể truyền trực tiếp Field Parameter vào bên trong hàm `RANKX(...)`**, cách làm chuẩn và chạy 100% là:
     1. Vào **Home → Enter data**, tạo bảng `Rank Metric Selector` gồm 4 dòng `(Metric Order, Metric Name)`: `(1, "Pickups")`, `(2, "Revenue")`, `(3, "Avg Speed")`, `(4, "Density per km2")`. Tạo thêm Slicer chọn `Metric Name` (Single select).
     2. Tạo Measure `Selected Rank Metric` và đổi `[Total Pickups]` trong `Zone Rank in Borough` thành `[Selected Rank Metric]`, đồng thời đặt `[Selected Rank Metric]` lên trục X của Bar Chart:

```dax
// --- Optional Dynamic Metric Switcher inside 02_Ranking_TopN ---

Selected Rank Metric =
VAR _Choice = SELECTEDVALUE('Rank Metric Selector'[Metric Name], "Pickups")
RETURN
SWITCH(
    _Choice,
    "Revenue", [Total Revenue (USD)],
    "Avg Speed", [Avg Speed (km/h)],
    "Density per km2", [Pickup Density (Trips per km2)],
    [Total Pickups]
)
```

### 5.4. Cấu hình Edit Interactions & Nút Reset Filters

> [!CAUTION]
> **Bước sống còn để ③ và ④ không đá nhau khi click!**
> Mặc định trong Power BI, khi bạn click 1 vùng trên **Shape Map**, nó sẽ lọc luôn cả **Top N Bar Chart** khiến biểu đồ Top N tụt xuống còn đúng 1 thanh!

* Chọn **Shape Map** → trên ribbon **Format** bấm **Edit interactions**:
  * Với tất cả KPI Cards, Fleet Donut Chart, Monthly Trend Chart: giữ biểu tượng **Filter** (cái phễu).
  * Với **Top N Bar Chart**: chọn **None** (vòng tròn gạch chéo) — để Top N Bar Chart luôn giữ nguyên danh sách Top N của cả Borough giúp người xem so sánh bối cảnh — VÀ đặt **Filter** từ **Top N Bar Chart → Zone Detail Cards** (để bấm vào thanh tên vùng trong Top N cũng soi được chỉ số chi tiết vùng đó!).
* **Tạo nút `Reset Filters`:** Vào **View → Bookmarks** → đặt lại toàn bộ slicer về trạng thái chuẩn (`Manhattan`, `Top N = 10`) → bấm **Add** đặt tên `BM_Reset_Geo` → chèn 1 nút **Reset Button** ở góc trên phải gắn Action = Bookmark `BM_Reset_Geo`.

### 5.5. Checklist Kiểm thử Mốc 1 (Phải Pass 4/4 trước khi sang Giai đoạn 5)

- [ ] **Test 1 (Feature ③ — Map Click):** Click vào *JFK Airport* hoặc *Midtown Center* trên Shape Map → Header card đổi đúng tên vùng, toàn bộ KPI cards và Fleet Donut cập nhật tức thì < 1s.
- [ ] **Test 2 (Feature ③ — Hover):** Rê chuột lên bất kỳ vùng nào → hiện đúng Tooltip `TT_Zone_Hover` không bị `Blank`.
- [ ] **Test 3 (Feature ④ — Borough + Top N):** Chọn `Manhattan` + kéo Top N = `10` → biểu đồ thanh hiển thị đúng 10 vùng hàng đầu của Manhattan; đổi sang `Queens` → thấy ngay *JFK Airport* và *LaGuardia Airport* đứng đầu; kéo Top N lên `15` → biểu đồ giãn thành 15 vùng.
- [ ] **Test 4 (Clear Selection):** Bấm lại vào vùng đang chọn hoặc bấm nút `Reset Filters` → trang trở về tổng hợp toàn Borough mượt mà.

---

## 6. Giai đoạn 5 (MỐC 2 — Nâng cấp 1): Bộ lọc Khung giờ, Ngày trong tuần & Kỳ thời gian

Bây giờ bạn mở rộng trang bằng các chiều thời gian đã được PySpark chuẩn bị sẵn trong `gold_geo_zone_activity`:

### 6.1. Thêm Thanh Slicer Thời gian & Hãng xe

Thêm 4 Slicer dạng Tile/Dropdown gọn gàng vào thanh lọc bên trên hoặc cột trái:
1. **Month (`dim_calendar[month_label]`):** `Jan 2025`, `Feb 2025`, `Mar 2025`, `Apr 2025`.
2. **Fleet Type (`dim_fleet[fleet_label]`):** `High-Volume FHV (Uber/Lyft)`, `Yellow Medallion Taxi`, `For-Hire Vehicle (FHV)`, `Green Boro Taxi` *(dùng `dim_fleet` để lọc đồng bộ cả Activity Mart lẫn OD Matrix)*.
3. **Day Type (`gold_geo_zone_activity[day_type]`):** `Weekday`, `Weekend`.
4. **Time Bucket (`gold_geo_zone_activity[time_bucket]`):** `01_Night` → `05_Late Evening`.

### 6.2. Measure Tăng trưởng MoM theo Vùng (`Pickups MoM %`)

```dax
// --- Folder: 01_Core_KPIs ---

Pickups Prev Month =
IF(
    HASONEVALUE(dim_calendar[year_month]),
    VAR _CurrentOrder = SELECTEDVALUE(dim_calendar[sort_order])
    VAR _PrevOrder =
        CALCULATE(
            MAX(dim_calendar[sort_order]),
            REMOVEFILTERS(dim_calendar),
            dim_calendar[sort_order] < _CurrentOrder
        )
    RETURN
    IF(
        NOT ISBLANK(_PrevOrder),
        CALCULATE(
            [Total Pickups],
            REMOVEFILTERS(dim_calendar),
            dim_calendar[sort_order] = _PrevOrder
        )
    )
)

Pickups MoM (%) =
DIVIDE([Total Pickups] - [Pickups Prev Month], [Pickups Prev Month])
```

*(Measure được bọc `HASONEVALUE(dim_calendar[year_month])` nên khi người dùng xem cả 4 tháng cùng lúc, ô `Pickups MoM (%)` tự động ẩn `Blank` thay vì so sánh sai tổng 4 tháng với riêng tháng 3; chỉ khi chọn đúng 1 tháng cụ thể như `Feb/Mar/Apr 2025` mới hiển thị % tăng giảm so với tháng liền trước.)*

### 6.3. Biểu đồ Nhịp điệu 5 Khung giờ (**Zone 5-Bucket Rhythm Chart**)

* Chèn **Clustered column chart**:
  * **X-axis:** `gold_geo_zone_activity[time_bucket]`.
  * **Y-axis:** `_Measures[Total Pickups]`.
  * **Legend:** `gold_geo_zone_activity[day_type]` (`Weekday` vs `Weekend`).
* **Giá trị kể chuyện khi Demo:** Click vào *Financial District* thấy cột `Morning/Evening Rush` ngày thường dựng đứng; click vào *East Village* thấy cột `Late Evening` cuối tuần vượt trội hẳn lên!

---

## 7. Giai đoạn 6 (MỐC 3 — Nâng cấp 2): Origin–Destination (OD) Flow & Top Corridors

Tính năng này khai thác bảng `gold_geo_od_matrix.parquet` để trả lời câu hỏi: **"Khách đón tại vùng này sẽ đi đâu nhiều nhất, đi mất bao lâu và hết bao nhiêu tiền?"**

### 7.1. DAX Measures cho OD Flow (`03_OD_Corridors`)

```dax
// --- Folder: 03_OD_Corridors ---

OD Trips =
SUM(gold_geo_od_matrix[trip_count])

OD Total Outflow All Destinations =
CALCULATE(
    [OD Trips],
    REMOVEFILTERS(
        gold_geo_od_matrix[dropoff_zone_id],
        gold_geo_od_matrix[dropoff_zone_name],
        gold_geo_od_matrix[dropoff_borough]
    )
)

OD Share of Outflow (%) =
DIVIDE([OD Trips], [OD Total Outflow All Destinations])

OD Avg Distance (km) =
DIVIDE(
    SUM(gold_geo_od_matrix[sum_distance_km]),
    SUM(gold_geo_od_matrix[distance_valid_trips])
)

OD Avg Duration (min) =
DIVIDE(
    SUM(gold_geo_od_matrix[sum_duration_minutes]),
    [OD Trips]
)

OD Avg Speed (km/h) =
DIVIDE(
    SUM(gold_geo_od_matrix[sum_speed_kmh]),
    SUM(gold_geo_od_matrix[speed_valid_trips])
)

OD Avg Fare (USD) =
DIVIDE(
    SUM(gold_geo_od_matrix[sum_fare_usd]),
    SUM(gold_geo_od_matrix[fare_valid_trips])
)

Intra-Borough Flow Share (%) =
DIVIDE(
    CALCULATE([OD Trips], gold_geo_od_matrix[is_intra_borough] = TRUE()),
    [OD Trips]
)

OD Rank =
IF(
    ISINSCOPE(gold_geo_od_matrix[dropoff_zone_name]) && NOT ISBLANK([OD Trips]),
    RANKX(
        ALLSELECTED(
            gold_geo_od_matrix[dropoff_zone_name],
            gold_geo_od_matrix[dropoff_borough]
        ),
        [OD Trips],
        ,
        DESC,
        DENSE
    )
)

OD Top 10 Flag =
IF(NOT ISBLANK([OD Rank]) && [OD Rank] <= 10, 1, 0)
```

> [!NOTE]
> Vì bảng `gold_geo_od_matrix` ở grain `(year_month, fleet_type, pickup_zone_id, dropoff_zone_id)` (nối với `dim_taxi_zone`, `dim_calendar` và `dim_fleet`), hai Slicer `day_type` và `time_bucket` của bảng Activity không ảnh hưởng tới bảng OD — có thể ghi chú nhỏ ở tiêu đề bảng: *`Top 10 Outbound Corridors (Monthly x Fleet)`* để người xem hiểu đúng phạm vi dữ liệu.

### 7.2. Xây dựng Bảng Top 10 Tuyến đến & Ma trận Liên quận

1. **Top 10 Outbound Corridors Table (Table visual):**
   * **Columns:** `dropoff_zone_name`, `dropoff_borough`, `OD Trips`, `OD Share of Outflow (%)`, `OD Avg Distance (km)`, `OD Avg Duration (min)`, `OD Avg Speed (km/h)`, `OD Avg Fare (USD)`.
   * **Filters on this visual:** `OD Top 10 Flag` **`is 1`** *(và tùy chọn `is_self_loop = False` để lọc chuyến nội khu nếu muốn tập trung tuyến liên vùng)*.
   * **Conditional Formatting:** Bật **Data bars** cho cột `OD Trips` và **Background color scale** (Đỏ → Vàng → Xanh) cho `OD Avg Speed (km/h)` để nhận diện ngay tuyến nào hay kẹt xe.
2. **Inter-Borough Mobility Matrix (Matrix hoặc Ribbon Chart):**
   * **Rows:** `dim_taxi_zone[borough]` *(Origin Borough)*.
   * **Columns:** `gold_geo_od_matrix[dropoff_borough]` *(Destination Borough)*.
   * **Values:** `[OD Trips]` (kèm Conditional Formatting tạo Heatmap ma trận 5×5 cực trực quan).
3. *(Tùy chọn nâng cấp Arc Lines trên bản đồ)* **Vẽ đường cong OD bằng Custom Visual miễn phí (`Icon Map` hoặc `Flow Map`):**
   * Trên ribbon **Home → Get more visuals** tìm **Icon Map** (miễn phí, nối trực tiếp `pickup_lon, pickup_lat` tới `dropoff_lon, dropoff_lat` theo cột `OD Trips` làm độ dày nét).
   * **Khuyến nghị an toàn khi demo:** Luôn giữ **Bảng Top 10 Corridors + Matrix** làm chuẩn chính (chạy offline 100%, không cần Internet/tài khoản Microsoft AppSource), chỉ thêm Icon Map ở tab/bookmark phụ nếu trường không chặn tải Custom Visual.

---

## 8. Giai đoạn 7 (MỐC 4 — Nâng cấp 3): Bản đồ Net Flow & Khuyến nghị Điều phối (Prescriptive BI)

Tính năng này biến Dashboard từ mô tả (*Descriptive*) thành **hỗ trợ ra quyết định (*Prescriptive BI*)**: chỉ ra khu vực nào đang thiếu xe trầm trọng và nên điều xe rỗng từ đâu sang đâu.

### 8.1. DAX Measures cho Net Flow & Khuyến nghị Điều phối (`04_NetFlow_Dispatch`)

```dax
// --- Folder: 04_NetFlow_Dispatch ---

Net Flow =
[Total Pickups] - [Total Dropoffs]

Imbalance Ratio (%) =
DIVIDE([Net Flow], [Total Pickups] + [Total Dropoffs])

Net Flow Status =
VAR _Net = [Net Flow]
RETURN
SWITCH(
    TRUE(),
    ISBLANK(_Net), BLANK(),
    _Net > 500, "High Deficit (Need Drivers)",
    _Net < -500, "High Surplus (Excess Empty Cabs)",
    "Balanced Zone"
)

Prescriptive Dispatch Advisory =
VAR _CurrentBoroughs = VALUES(dim_taxi_zone[borough])
VAR _ZonesInBorough =
    FILTER(
        CALCULATETABLE(
            VALUES(dim_taxi_zone[zone_name]),
            REMOVEFILTERS(dim_taxi_zone),
            _CurrentBoroughs,
            dim_taxi_zone[has_geometry] = TRUE()
        ),
        NOT ISBLANK([Net Flow])
    )
VAR _DeficitZones = FILTER(_ZonesInBorough, [Net Flow] > 0)
VAR _SurplusZones = FILTER(_ZonesInBorough, [Net Flow] < 0)
VAR _TopDeficit = TOPN(1, _DeficitZones, [Net Flow], DESC)
VAR _TopSurplus = TOPN(1, _SurplusZones, [Net Flow], ASC)
VAR _DefName = MAXX(_TopDeficit, dim_taxi_zone[zone_name])
VAR _DefVal = MAXX(_TopDeficit, [Net Flow])
VAR _SurName = MAXX(_TopSurplus, dim_taxi_zone[zone_name])
VAR _SurVal = ABS(MAXX(_TopSurplus, [Net Flow]))
RETURN
SWITCH(
    TRUE(),
    NOT ISBLANK(_DefName) && NOT ISBLANK(_SurName),
        "DISPATCH ACTION: Reposition idle drivers from [" & _SurName & "] (+" & FORMAT(_SurVal, "#,##0")
        & " surplus dropoffs) toward [" & _DefName & "] (" & FORMAT(_DefVal, "#,##0") & " unmet pickup deficit).",
    NOT ISBLANK(_DefName),
        "ALERT: All zones in this filter show pickup deficit — highest shortage at [" & _DefName & "] (" & FORMAT(_DefVal, "#,##0") & "). Pull cabs from neighboring boroughs.",
    NOT ISBLANK(_SurName),
        "SURPLUS: Excess empty vehicles in scope — peak staging surplus at [" & _SurName & "] (+" & FORMAT(_SurVal, "#,##0") & ").",
    "Select a borough or time window to compute dispatch recommendations."
)
```

*(Nhờ dùng `REMOVEFILTERS(dim_taxi_zone)` kết hợp giữ `_CurrentBoroughs` và tách riêng `_DeficitZones` / `_SurplusZones`, ngay cả khi bạn đang click chọn 1 vùng trên bản đồ thì khung Khuyến nghị vẫn so sánh chuẩn xác cặp vùng thừa–thiếu nhất trong toàn Borough đang chọn mà không bao giờ bị lỗi `"from [Midtown] toward [Midtown]"`.)*

### 8.2. Kỹ thuật Pro Power BI: Chuyển lớp Bản đồ bằng Bookmark View Tabs

Shape Map chỉ nhận 1 thước màu tại một thời điểm. Để chuyển mượt giữa **Demand Map (Thước tuần tự)**, **Net Flow Map (Thước phân kỳ 3 màu Đỏ–Xám–Xanh)** và **Congestion Map (Giai đoạn 8)** mà **không mất bộ lọc Slicer**:

1. **Nhân bản 3 Shape Map chồng khít lên nhau** (cùng vị trí X, Y, Width, Height):
   * `Map_Demand` *(Color saturation = `Total Pickups`, xanh dương/vàng tuần tự)*
   * `Map_NetFlow` *(Color saturation = `Net Flow`)* → vào **Fill colors** bật **Diverging**:
     * Minimum (Âm sâu = Thừa xe): `#2563EB` (Xanh dương)
     * Center (`0` = Cân bằng): `#E5E7EB` (Xám trung tính)
     * Maximum (Dương cao = Thiếu xe trầm trọng): `#DC2626` (Đỏ cảnh báo)
     * *(Nhớ giữ Filter visual `dim_taxi_zone[has_geometry] is True`; đặt tên rõ ràng trong Selection Pane)*
   * `Map_Congestion` *(sẽ cấu hình ở Giai đoạn 8)*
2. Mở **View → Selection** và **View → Bookmarks**:
   * **Bước sống còn:** Khi tạo 3 Bookmark (`BM_Map_Demand`, `BM_Map_NetFlow`, `BM_Map_Congestion`), bấm dấu `...` trên từng Bookmark và **BỎ TÍCH `Data`** *(chỉ giữ `Display` và `Current page`)*. Làm vậy thì khi người dùng đang lọc *Evening Rush* của *Manhattan*, bấm chuyển sang tab **Net Flow Map** vẫn giữ nguyên bộ lọc *Evening Rush*!
3. Chèn 3 nút tab phía trên bản đồ: **`Demand Volume`** | **`Supply-Demand Net Flow`** | **`Traffic Congestion`**, gán Action = Bookmark tương ứng.
4. Đặt 1 Card dài dạng banner phía trên/dưới bản đồ hiển thị `_Measures[Prescriptive Dispatch Advisory]`.

---

## 9. Giai đoạn 8 (MỐC 5 — Nâng cấp 4): Phân tích Ùn tắc, Vận tốc, Wait Time & Phí CBD 2025

Từ ngày **05/01/2025**, New York chính thức áp dụng **Congestion Relief Zone Tolling (CBD Congestion Fee)** tại Manhattan từ phố 60 trở xuống (`$0.75` cho taxi vàng/xanh, `$1.50` cho Uber/Lyft). Vì dữ liệu của bạn là **Q1–04/2025**, việc đưa chỉ số này vào trang GIS sẽ cực kỳ thời sự và gây ấn tượng mạnh với giảng viên!

### 9.1. DAX Measures cho Ùn tắc & CBD Fee (`05_Congestion_CBD`)

```dax
// --- Folder: 05_Congestion_CBD ---

Avg App Wait Time (min) =
DIVIDE(
    SUM(gold_geo_zone_activity[sum_wait_minutes]),
    SUM(gold_geo_zone_activity[wait_valid_trips])
)

Total CBD Congestion Fee (USD) =
SUM(gold_geo_zone_activity[sum_cbd_fee_usd])

CBD Fee Share of Revenue (%) =
DIVIDE([Total CBD Congestion Fee (USD)], [Total Revenue (USD)])

CBD Trip Penetration (%) =
DIVIDE(SUM(gold_geo_zone_activity[cbd_charged_trips]), [Total Pickups])

Congestion Tier =
VAR _Spd = [Avg Speed (km/h)]
RETURN
SWITCH(
    TRUE(),
    ISBLANK(_Spd), BLANK(),
    _Spd < 15, "Severe (< 15 km/h)",
    _Spd <= 25, "Moderate (15-25 km/h)",
    "Smooth (> 25 km/h)"
)
```

### 9.2. Các Biểu đồ cho Giai đoạn 8

1. **Cấu hình `Map_Congestion` (Bookmark thứ 3):**
   * Dùng `dim_taxi_zone[location_id]` và **Color saturation = `_Measures[Avg Speed (km/h)]`**, bộ lọc visual `dim_taxi_zone[has_geometry] is True`.
   * Đặt thang màu đảo ngược cảnh báo kẹt xe: Minimum (`10 km/h`) = **Đỏ `#DC2626`**, Center (`22 km/h`) = **Vàng `#F59E0B`**, Maximum (`45 km/h`) = **Xanh lá `#16A34A`**.
   * *(Gợi ý thêm)*: Nếu muốn khoe riêng tác động chính sách phí tắc nghẽn 2025, có thể thêm biểu đồ cột nhỏ **CBD Congestion Fee by Borough** (`cbd_congestion_fee`) để thấy >85% số tiền thu được tập trung tại khu vực lõi Manhattan dưới phố 60!
2. **Congestion Quadrant Scatter Chart (Scatter chart):**
   * **Details:** `dim_taxi_zone[zone_name]`.
   * **X-axis:** `_Measures[Avg Speed (km/h)]`.
   * **Y-axis:** `_Measures[Avg App Wait Time (min)]` *(phản ánh thời gian chờ xe Uber/Lyft FHVHV)*.
   * **Size:** `_Measures[Total Pickups]`.
   * **Legend:** `dim_taxi_zone[borough]`.
   * **Filters on this visual:** kéo `dim_taxi_zone[has_geometry]` → **`is True`** *(ẩn vùng `264=Unknown` và `265=Outside of NYC` để biểu đồ phân tán sạch đẹp)*.
   * Thêm đường **Constant Line** dọc tại `X = 18 km/h` và ngang tại `Y = 4.5 min` để chia 4 góc phần tư — góc trên-trái (vận tốc chậm + chờ lâu) chính là các điểm đen ùn tắc cần ưu tiên điều phối.

---

## 10. Giai đoạn 9: Giao diện 16:9, Bộ Theme Light/Dark JSON, Checklist Rubric & Kịch bản Demo

### 10.1. Bố cục Wireframe Chuẩn 16:9 (`1600 × 900 px`)

```text
+---------------------------------------------------------------------------------------------------+
| NYC TLC MOBILITY | GEOGRAPHIC ANALYSIS        [Month] [Fleet] [Day Type] [Time Bucket] [Reset]    |
+---------------------------------------------------------------------------------------------------+
| [ DEMAND VOLUME ] [ NET FLOW (SUPPLY-DEMAND) ] [ CONGESTION & CBD ]     | Borough: [Manhattan v]  |
|-------------------------------------------------------------------------+-------------------------|
|                                                                         | ZONE DETAIL INSPECTOR   |
|                                                                         | Selected: Midtown Ctr   |
|                        INTERACTIVE SHAPE MAP                            | +------+ +------+ +---+ |
|                        (263 NYC Taxi Zones)                             | |Trips | |Fare  | |Spd| |
|                                                                         | +------+ +------+ +---+ |
|                     Click any zone to inspect                           | +---------------------+ |
|                     Hover for TT_Zone_Hover                             | | Fleet Mix (Donut)   | |
|                                                                         | +---------------------+ |
|                                                                         | TOP N ZONES IN BOROUGH  |
|  +-------------------------------------------------------------------+  | Top N Slider: [===10==] |
|  | DISPATCH ACTION: Reposition from [A] (+4.2k) -> [B] (5.1k deficit)|  | 1. Midtown Center ===== |
|  +-------------------------------------------------------------------+  | 2. Times Sq     ====    |
|-------------------------------------------------------------------------| 3. Penn Station ===     |
| TOP 10 OUTBOUND CORRIDORS (FROM CLICKED ZONE) | RHYTHM 5 BUCKETS /      | 4. East Village ==      |
| Dropoff Zone | Trips | Dist | Speed | Fare    | CONGESTION SCATTER      | ...                     |
+---------------------------------------------------------------------------------------------------+
```

*(Mẹo căn chỉnh GUI đạt chuẩn "modern GUI": Chừa `12–16 px` khoảng trống giữa các thẻ, bo góc **Rounded corners = `10 px`**, bật Shadow nhẹ hoặc viền `1 px` tinh tế, dùng font **`Segoe UI`** đồng nhất, tắt toàn bộ tiêu đề thừa ở trục X/Y khi tên biểu đồ đã nói rõ).*

### 10.2. Bộ Theme Light & Dark JSON Sẵn sàng Import vào Power BI

Bạn lưu 2 file JSON sau vào thư mục `NYC_TLC/dashboards/themes/`, sau đó vào Power BI → **View → Themes (mũi tên sổ xuống) → Browse for themes** để chuyển qua lại tức thì:
* **Chụp hình chèn Báo cáo PDF / In ấn:** Dùng **`theme_nyc_light.json`**.
* **Quay Video Demo / Trình chiếu Slide tối:** Dùng **`theme_nyc_dark.json`**.

#### File 1 — `theme_nyc_light.json` (Clean Light Executive BI)
```json
{
  "name": "NYC TLC Mobility Light",
  "dataColors": [
    "#0284C7",
    "#F59E0B",
    "#10B981",
    "#6366F1",
    "#EF4444",
    "#0D9488",
    "#8B5CF6",
    "#64748B"
  ],
  "background": "#F8FAFC",
  "foreground": "#0F172A",
  "tableAccent": "#0284C7",
  "maximum": "#0369A1",
  "center": "#E2E8F0",
  "minimum": "#DC2626",
  "visualStyles": {
    "*": {
      "*": {
        "background": [
          {
            "color": { "solid": { "color": "#FFFFFF" } },
            "transparency": 0
          }
        ],
        "border": [
          {
            "show": true,
            "color": { "solid": { "color": "#E2E8F0" } },
            "radius": 10
          }
        ],
        "title": [
          {
            "fontFamily": "Segoe UI Semibold",
            "fontSize": 12,
            "fontColor": { "solid": { "color": "#0F172A" } }
          }
        ]
      }
    },
    "page": {
      "*": {
        "background": [
          {
            "color": { "solid": { "color": "#F1F5F9" } },
            "transparency": 0
          }
        ]
      }
    }
  }
}
```

#### File 2 — `theme_nyc_dark.json` (Dark Mobility Control Room)
```json
{
  "name": "NYC TLC Mobility Dark",
  "dataColors": [
    "#F5B700",
    "#06B6D4",
    "#22C55E",
    "#A855F7",
    "#EF4444",
    "#FB923C",
    "#38BDF8",
    "#94A3B8"
  ],
  "background": "#0B1120",
  "foreground": "#F8FAFC",
  "tableAccent": "#F5B700",
  "maximum": "#F5B700",
  "center": "#334155",
  "minimum": "#38BDF8",
  "visualStyles": {
    "*": {
      "*": {
        "background": [
          {
            "color": { "solid": { "color": "#111827" } },
            "transparency": 0
          }
        ],
        "border": [
          {
            "show": true,
            "color": { "solid": { "color": "#1E293B" } },
            "radius": 10
          }
        ],
        "title": [
          {
            "fontFamily": "Segoe UI Semibold",
            "fontSize": 12,
            "fontColor": { "solid": { "color": "#F8FAFC" } }
          }
        ],
        "labels": [
          {
            "color": { "solid": { "color": "#CBD5E1" } }
          }
        ],
        "categoryAxis": [
          {
            "labelColor": { "solid": { "color": "#94A3B8" } }
          }
        ],
        "valueAxis": [
          {
            "labelColor": { "solid": { "color": "#94A3B8" } }
          }
        ]
      }
    },
    "page": {
      "*": {
        "background": [
          {
            "color": { "solid": { "color": "#0B1120" } },
            "transparency": 0
          }
        ]
      }
    }
  }
}
```

### 10.3. Bảng So sánh Giải pháp Thay thế *(Chèn thẳng vào Báo cáo PDF để lấy điểm Bonus)*

| Khía cạnh | Giải pháp Nhóm áp dụng | Giải pháp Thay thế | Lý do lựa chọn & Đánh đổi |
| :--- | :--- | :--- | :--- |
| **Nguồn dữ liệu BI** | **PySpark Pre-aggregated Gold Parquet + Power BI Import** | Power BI DirectQuery vào Silver / DuckDB ODBC | Giảm dữ liệu từ **100.7 triệu dòng Silver** xuống vài trăm nghìn dòng Gold, giúp click chéo trên bản đồ phản hồi **tức thì (< 0.5s)** thay vì chờ quét lại toàn bộ ổ đĩa mỗi lần click. |
| **Bản đồ Không gian** | **Custom Shape Map (`EPSG:4326` TopoJSON)** | Azure Map / ArcGIS Map | Shape Map vẽ ranh giới chính xác tuyệt đối 263 vùng hành chính NYC TLC, hoạt động **100% offline** (không phụ thuộc tài khoản tổ chức hay hạn mức API khi chấm bài). |
| **Công cụ Hiển thị GIS** | **Power BI Desktop** | Python Streamlit + PyDeck/Plotly | Power BI cung cấp Cross-filtering, Bookmark tabs và Parameter mượt mà; nhược điểm không vẽ được đường cong 3D OD tự nhiên được khắc phục bằng bảng **Top 10 OD Corridors** kết hợp **Ma trận liên quận** và kiến trúc Gold dùng chung. |

### 10.4. Checklist Tự chấm Rubric Level 5 (Trước khi quay Video & Nộp bài 20/12/2026)

- [ ] **Dữ liệu sạch & đối soát:** `SUM(pickup_trips) == SUM(dropoff_trips)` và Zone `26 (Borough Park)` không bị dồn dữ liệu khuyết của FHV.
- [ ] **Đủ 2 tính năng bắt buộc ③ & ④:** Click vùng xem chỉ số chi tiết + Xếp hạng Top N động theo Borough.
- [ ] **Đủ 4 nâng cấp GIS (> 6 features toàn trang):** Bộ lọc Khung giờ/Tháng/Fleet + Top 10 OD Corridors + Net Flow & Prescriptive Dispatch + Ùn tắc/Wait Time/2025 CBD Fee.
- [ ] **Chứng cứ Báo cáo:** Chụp màn hình Model view (Star Schema), bảng đối soát PySpark trong terminal, và so sánh giao diện rõ nét (chỉ dùng ảnh Light Mode hoặc Dark Mode độ phân giải cao 1920×1080).
- [ ] **Video Demo (khung 5 phút cho phần Geographic Analysis):**
  1. *(0:00–0:45)* Giới thiệu nhanh kiến trúc từ 100.7M dòng Silver → 5 file Gold Parquet (`dim_taxi_zone`, `dim_calendar`, `dim_fleet`, `gold_geo_zone_activity`, `gold_geo_od_matrix`) + `nyc_taxi_zones.topojson`.
  2. *(0:45–2:00)* Demo **④** chọn `Manhattan` / `Queens`, kéo `Top N = 5 → 15`, rồi demo **③** click thẳng lên *JFK Airport* và *Midtown Center* (chỉ rõ Tooltip + Fleet Donut + MoM%).
  3. *(2:00–3:00)* Bật lọc `Evening Rush` vs `Late Evening (Weekend)` trên *East Village* và *Financial District*, chỉ ra Top 10 OD Corridors thay đổi tức thì theo vùng vừa click.
  4. *(3:00–4:15)* Bấm tab **Supply–Demand Net Flow**, chuyển sang `Evening Rush`, đọc khung **Prescriptive Dispatch Advisory** chỉ ra nơi thừa xe và nơi thiếu xe để điều phối.
  5. *(4:15–5:00)* Bấm tab **Congestion & CBD**, chỉ vùng kẹt xe trên Scatter Quadrant và tổng thu `CBD Congestion Fee 2025` ở lõi Manhattan.
