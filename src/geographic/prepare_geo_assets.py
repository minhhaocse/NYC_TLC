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
        raise FileNotFoundError(f"Missing shapefile at {shp_path}. Run src.etl.ingestion first.")
    if not lookup_path.exists():
        raise FileNotFoundError(f"Missing lookup CSV at {lookup_path}. Run src.etl.ingestion first.")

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
    gdf_wgs84["wkt"] = gdf_wgs84.geometry.to_wkt()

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

    geo_attrs = gdf[["LocationID", "centroid_lat", "centroid_lon", "area_km2"]].merge(
        gdf_wgs84[["LocationID", "wkt"]], on="LocationID", how="left"
    )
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
            "wkt",
        ]
    ].sort_values("location_id").reset_index(drop=True)

    # Preserve cluster enrichment if Zone Clustering Gold marts already exist
    cluster_assign_path = GOLD_DIR / "clustering" / "gold_cluster_zone_assignments.parquet"
    if cluster_assign_path.exists():
        c_df = pd.read_parquet(cluster_assign_path)
        ref_p = "Full Year 2025" if "Full Year 2025" in c_df["time_period"].values else c_df["time_period"].iloc[0]
        km_ref = c_df[(c_df["time_period"] == ref_p) & (c_df["algorithm"] == "K-Means")][
            ["location_id", "cluster_id", "zone_group"]
        ].rename(columns={"zone_group": "cluster_group"})
        km_ref["cluster_label"] = km_ref["cluster_id"] + ": " + km_ref["cluster_group"]
        dim_zone = dim_zone.merge(km_ref, on="location_id", how="left")
        dim_zone["cluster_id"] = dim_zone["cluster_id"].fillna("Unassigned")
        dim_zone["cluster_group"] = dim_zone["cluster_group"].fillna("Unassigned / No Activity")
        dim_zone["cluster_label"] = dim_zone["cluster_label"].fillna("Unassigned")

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
