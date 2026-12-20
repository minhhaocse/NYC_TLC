"""Power BI Project (PBIP + TMDL + PBIR) Generator for Zone Cluster Outlook.

Generates a ready-to-open Power BI Project in `dashboards/cluster/`:
- `NYC_TLC_Zone_Cluster.pbip`
- `NYC_TLC_Zone_Cluster.SemanticModel/` (TMDL 1601 Star Schema + DAX Measures)
- `NYC_TLC_Zone_Cluster.Report/` (PBIR 2.0.0 2-page report + hidden hover tooltip)

Reuses the Fluent2 base theme, custom light theme, and NYC Taxi Zone TopoJSON
directly from `dashboards/geographic/NYC_TLC_Geographic_Backup_v1.pbix`.
"""

import argparse
import json
import logging
from pathlib import Path
import shutil
from typing import Any, Dict, List, Tuple
import uuid
import zipfile

from src.config import GOLD_DIR, LOGS_DIR, PROJECT_ROOT

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOGS_DIR / "build_pbip.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("BuildClusterPBIP")

DASHBOARDS_DIR = PROJECT_ROOT / "dashboards"
CLUSTER_DASHBOARD_DIR = DASHBOARDS_DIR / "cluster"
BACKUP_PBIX_PATH = DASHBOARDS_DIR / "geographic" / "NYC_TLC_Geographic_Backup_v1.pbix"
CLUSTER_GOLD_DIR = GOLD_DIR / "clustering"

PROJECT_NAME = "NYC_TLC_Zone_Cluster"
PBIP_FILE = CLUSTER_DASHBOARD_DIR / f"{PROJECT_NAME}.pbip"
SM_DIR = CLUSTER_DASHBOARD_DIR / f"{PROJECT_NAME}.SemanticModel"
RPT_DIR = CLUSTER_DASHBOARD_DIR / f"{PROJECT_NAME}.Report"

UUID_NS = uuid.UUID("7f3d5a1c-4b2e-4f10-9a8d-202512170001")

BASE_THEME_NAME = "Fluent2-CY26SU11"
BASE_THEME_FILE = "Fluent2-CY26SU11.json"
CUSTOM_THEME_FILE = "NYC_TLC_Mobility_Light5050693720743265.json"
TOPOJSON_FILE = "nyc_taxi_zones4259516681459834.topojson"

PAGE_SPATIAL_ID = "c1a00000000000000001"
PAGE_PROFILES_ID = "c1a00000000000000004"
PAGE_TOOLTIP_ID = "c1a00000000000000003"


def det_uuid(key: str) -> str:
    """Returns a deterministic UUID string for reproducible TMDL lineageTags."""
    return str(uuid.uuid5(UUID_NS, key))


def det_hex_id(key: str) -> str:
    """Returns a deterministic 20-char hex visual/filter ID matching PBIR conventions."""
    return uuid.uuid5(UUID_NS, key).hex[:20]


def write_text(path: Path, content: str) -> None:
    """Writes UTF-8 text ensuring parent directories exist."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json(path: Path, obj: Any) -> None:
    """Writes formatted, deterministic JSON ensuring parent directories exist."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


# ==============================================================================
# 1. SEMANTIC MODEL (TMDL) GENERATION
# ==============================================================================
def build_parquet_partition_m(parquet_filename: str, add_cluster_sort_order: bool = False) -> List[str]:
    """Builds tab-indented Power Query M source reading a Parquet via pClusterGoldFolderPath."""
    if add_cluster_sort_order:
        return [
            f"\tpartition {parquet_filename.removesuffix('.parquet')} = m",
            "\t\tmode: import",
            "\t\tsource =",
            "\t\t\tlet",
            f'\t\t\t\tSource = Parquet.Document(File.Contents(pClusterGoldFolderPath & "\\{parquet_filename}"), [Compression=null, LegacyColumnNameEncoding=false, MaxDepth=null]),',
            '\t\t\t\tAddOrder = Table.AddColumn(Source, "cluster_sort_order", each if Text.StartsWith([cluster_label], "C0") then 1 else if Text.StartsWith([cluster_label], "C1") then 2 else if Text.StartsWith([cluster_label], "C2") then 3 else if Text.StartsWith([cluster_label], "C3") then 4 else if Text.StartsWith([cluster_label], "D0") then 10 else if Text.StartsWith([cluster_label], "D1") then 11 else if Text.StartsWith([cluster_label], "D2") then 12 else if Text.StartsWith([cluster_label], "D3") then 13 else 99, Int64.Type),',
            '\t\t\t\tSorted = Table.Sort(AddOrder, {{"cluster_sort_order", Order.Ascending}, {"cluster_label", Order.Ascending}})',
            "\t\t\tin",
            "\t\t\t\tSorted",
        ]
    return [
        f"\tpartition {parquet_filename.removesuffix('.parquet')} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\tlet",
        f'\t\t\t\tSource = Parquet.Document(File.Contents(pClusterGoldFolderPath & "\\{parquet_filename}"), [Compression=null, LegacyColumnNameEncoding=false, MaxDepth=null])',
        "\t\t\tin",
        "\t\t\t\tSource",
    ]


def build_table_tmdl(
    table_name: str,
    parquet_filename: str,
    columns: List[Tuple[str, str, Dict[str, str]]],
) -> str:
    """Builds a valid tab-indented TMDL table definition file."""
    lines: List[str] = [
        f"table {table_name}",
        f"\tlineageTag: {det_uuid(f'table:{table_name}')}",
        "",
    ]

    for col_name, dtype, extra in columns:
        summarize = extra.get("summarizeBy", "none")
        fmt = extra.get("formatString")
        sort_by = extra.get("sortByColumn")
        hidden = extra.get("isHidden", False)

        lines.append(f"\tcolumn {col_name}")
        lines.append(f"\t\tdataType: {dtype}")
        if hidden:
            lines.append("\t\tisHidden")
        if fmt:
            lines.append(f"\t\tformatString: {fmt}")
        lines.append(f"\t\tlineageTag: {det_uuid(f'col:{table_name}.{col_name}')}")
        lines.append(f"\t\tsummarizeBy: {summarize}")
        if sort_by:
            lines.append(f"\t\tsortByColumn: {sort_by}")
        lines.append(f"\t\tsourceColumn: {col_name}")
        lines.append("")
        lines.append("\t\tannotation SummarizationSetBy = Automatic")
        lines.append("")

    has_cluster_sort = any(c[0] == "cluster_sort_order" for c in columns)
    lines.extend(build_parquet_partition_m(parquet_filename, add_cluster_sort_order=has_cluster_sort))
    lines.append("")
    lines.append("\tannotation PBI_ResultType = Table")
    lines.append("")
    return "\n".join(lines)


def build_measures_tmdl() -> str:
    """Builds the `_Measures` TMDL table containing all DAX KPIs and dynamic selectors."""
    measures: List[Tuple[str, str, str]] = [
        (
            "Chosen Clusters (K)",
            "MAX('gold_cluster_kpis'[chosen_k])",
            "0",
        ),
        (
            "Noise Zones",
            "COALESCE(MAX('gold_cluster_kpis'[noise_zones]), 0)",
            "0",
        ),
        (
            "Silhouette Score",
            "AVERAGE('gold_cluster_kpis'[silhouette_score])",
            "0.000",
        ),
        (
            "Within-Cluster SSE",
            "AVERAGE('gold_cluster_kpis'[within_cluster_sse])",
            "#,##0.00",
        ),
        (
            "Cleaned Trips",
            "SUM('gold_cluster_zone_assignments'[total_pickups])",
            "#,##0",
        ),
        (
            "Active Zones",
            "DISTINCTCOUNT('gold_cluster_zone_assignments'[location_id])",
            "#,##0",
        ),
        (
            "Avg Daily Pickups",
            "AVERAGE('gold_cluster_zone_assignments'[avg_daily_pickups])",
            "#,##0.0",
        ),
        (
            "Pickup/Dropoff Ratio",
            "AVERAGE('gold_cluster_zone_assignments'[pickup_dropoff_ratio])",
            "0.00",
        ),
        (
            "Avg Trip Distance (km)",
            "AVERAGE('gold_cluster_zone_assignments'[avg_trip_distance]) * 1.60934",
            "0.00",
        ),
        (
            "Avg Tip (%)",
            "AVERAGE('gold_cluster_zone_assignments'[avg_tip_pct])",
            "0.0",
        ),
        (
            "Weekday Rush Share (%)",
            "AVERAGE('gold_cluster_zone_assignments'[weekday_rush_share])",
            "0.0",
        ),
        (
            "Late Night Weekend Share (%)",
            "AVERAGE('gold_cluster_zone_assignments'[late_night_weekend_share])",
            "0.0",
        ),
        (
            "Centroid Z-Score",
            "AVERAGE('gold_cluster_profile_long'[z_score])",
            "+0.00;-0.00;0.00",
        ),
        (
            "Selected Map Metric",
            """
			VAR _metric = SELECTEDVALUE('dim_metric_selector'[metric_id], "cluster_code")
			RETURN
			SWITCH(
				_metric,
				"avg_daily_pickups", [Avg Daily Pickups],
				"pickup_dropoff_ratio", [Pickup/Dropoff Ratio],
				"avg_trip_distance", [Avg Trip Distance (km)],
				"avg_tip_pct", [Avg Tip (%)],
				"weekday_rush_share", [Weekday Rush Share (%)],
				"late_night_weekend_share", [Late Night Weekend Share (%)],
				AVERAGE('gold_cluster_zone_assignments'[cluster_code])
			)
			""".strip(),
            "#,##0.00",
        ),
        (
            "Selected Zone Header",
            """
			VAR _zone = SELECTEDVALUE('dim_cluster_zone'[zone_name], "All NYC Zones")
			VAR _boro = SELECTEDVALUE('dim_cluster_zone'[borough], "All Boroughs")
			VAR _lbl = SELECTEDVALUE('gold_cluster_zone_assignments'[cluster_label], "Multi-Cluster")
			RETURN
			_zone & " (" & _boro & ") | " & _lbl
			""".strip(),
            "@",
        ),
        (
            "Active Scope Banner",
            """
			VAR _period = SELECTEDVALUE('dim_cluster_period'[time_period], "All Periods")
			VAR _algo = SELECTEDVALUE('dim_cluster_algorithm'[algorithm], "K-Means")
			VAR _selBoros = COUNTROWS(VALUES('dim_cluster_zone'[borough]))
			VAR _allBoros = COUNTROWS(ALL('dim_cluster_zone'[borough]))
			VAR _boro =
				SWITCH(
					TRUE(),
					_selBoros = 1, SELECTEDVALUE('dim_cluster_zone'[borough]),
					_selBoros >= _allBoros, "All Boroughs",
					"Multiple Selection (" & _selBoros & ")"
				)
			VAR _zones = FORMAT([Active Zones], "#,##0")
			VAR _noise = [Noise Zones]
			VAR _trips = FORMAT([Cleaned Trips], "#,##0")
			VAR _noiseTag = IF(_algo = "DBSCAN", " | Outliers: " & FORMAT(_noise, "0"), "")
			RETURN
			_period & " | " & _algo & _noiseTag & " | Borough: " & _boro & " (" & _zones & " zones) | Trips: " & _trips
			""".strip(),
            "@",
        ),
        (
            "Elbow SSE",
            "AVERAGE('gold_cluster_elbow'[inertia])",
            "#,##0.0",
        ),
        (
            "Elbow Silhouette",
            "AVERAGE('gold_cluster_elbow'[silhouette_score])",
            "0.000",
        ),
        (
            "Hourly Share (%)",
            "AVERAGE('gold_cluster_hourly_profile'[hourly_share_pct])",
            "0.00",
        ),
        (
            "Ops Zones",
            "SUM('gold_cluster_centroids'[zone_count])",
            "0",
        ),
        (
            "Ops Pickup Share (%)",
            "SUM('gold_cluster_centroids'[pickup_share_pct])",
            "0.0",
        ),
    ]

    lines: List[str] = [
        "table _Measures",
        f"\tlineageTag: {det_uuid('table:_Measures')}",
        "",
    ]

    for m_name, expr, fmt in measures:
        if "\n" in expr:
            lines.append(f"\tmeasure '{m_name}' =")
            for sub_line in expr.splitlines():
                lines.append(f"\t\t\t{sub_line.lstrip(chr(9))}")
        else:
            lines.append(f"\tmeasure '{m_name}' = {expr}")
        lines.append(f"\t\tformatString: {fmt}")
        lines.append(f"\t\tlineageTag: {det_uuid(f'measure:{m_name}')}")
        lines.append("")

    lines.extend(
        [
            "\tcolumn Placeholder",
            "\t\tdataType: int64",
            "\t\tisHidden",
            "\t\tformatString: 0",
            f"\t\tlineageTag: {det_uuid('col:_Measures.Placeholder')}",
            "\t\tsummarizeBy: none",
            "\t\tsourceColumn: Placeholder",
            "",
            "\t\tannotation SummarizationSetBy = Automatic",
            "",
            "\tpartition _Measures = m",
            "\t\tmode: import",
            "\t\tsource =",
            "\t\t\tlet",
            '\t\t\t\tSource = #table({"Placeholder"}, {{1}})',
            "\t\t\tin",
            "\t\t\t\tSource",
            "",
            "\tannotation PBI_ResultType = Table",
            "",
        ]
    )
    return "\n".join(lines)


def write_semantic_model() -> None:
    """Writes the complete TMDL SemanticModel folder for `NYC_TLC_Zone_Cluster`."""
    if SM_DIR.exists():
        shutil.rmtree(SM_DIR)

    def_dir = SM_DIR / "definition"
    tables_dir = def_dir / "tables"

    write_json(
        SM_DIR / ".platform",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": "SemanticModel", "displayName": PROJECT_NAME},
            "config": {"version": "2.0", "logicalId": det_uuid("platform:SemanticModel")},
        },
    )

    write_json(
        SM_DIR / "definition.pbism",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
            "version": "4.2",
            "settings": {},
        },
    )

    write_text(
        def_dir / "database.tmdl",
        "database\n\tcompatibilityLevel: 1601\n",
    )

    default_gold_path = str(CLUSTER_GOLD_DIR.resolve())
    write_text(
        def_dir / "expressions.tmdl",
        "\n".join(
            [
                f'expression pClusterGoldFolderPath = "{default_gold_path}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
                f"\tlineageTag: {det_uuid('expr:pClusterGoldFolderPath')}",
                "",
                "\tannotation PBI_NavigationStepName = Navigation",
                "",
                "\tannotation PBI_ResultType = Text",
                "",
            ]
        ),
    )

    table_specs: List[Tuple[str, str, List[Tuple[str, str, Dict[str, str]]]]] = [
        (
            "dim_cluster_period",
            "dim_cluster_period.parquet",
            [
                ("time_period", "string", {"sortByColumn": "sort_order"}),
                ("period_type", "string", {}),
                ("sort_order", "int64", {"formatString": "0"}),
            ],
        ),
        (
            "dim_cluster_algorithm",
            "dim_cluster_algorithm.parquet",
            [
                ("algorithm", "string", {"sortByColumn": "sort_order"}),
                ("sort_order", "int64", {"formatString": "0"}),
            ],
        ),
        (
            "dim_cluster_zone",
            "dim_cluster_zone.parquet",
            [
                ("location_id", "int64", {"formatString": "0"}),
                ("borough", "string", {}),
                ("zone_name", "string", {}),
                ("service_zone", "string", {}),
                ("has_geometry", "boolean", {"formatString": '"""TRUE"";""TRUE"";""FALSE"""'}),
            ],
        ),
        (
            "dim_cluster_feature",
            "dim_cluster_feature.parquet",
            [
                ("feature_key", "string", {}),
                ("feature_label", "string", {"sortByColumn": "sort_order"}),
                ("sort_order", "int64", {"formatString": "0"}),
            ],
        ),
        (
            "dim_metric_selector",
            "dim_metric_selector.parquet",
            [
                ("metric_id", "string", {}),
                ("metric_label", "string", {"sortByColumn": "sort_order"}),
                ("sort_order", "int64", {"formatString": "0"}),
            ],
        ),
        (
            "gold_cluster_zone_assignments",
            "gold_cluster_zone_assignments.parquet",
            [
                ("time_period", "string", {}),
                ("period_type", "string", {}),
                ("total_days", "int64", {"formatString": "0"}),
                ("location_id", "int64", {"formatString": "0"}),
                ("borough", "string", {}),
                ("zone_name", "string", {}),
                ("service_zone", "string", {}),
                ("total_pickups", "int64", {"formatString": "#,##0", "summarizeBy": "sum"}),
                ("total_dropoffs", "int64", {"formatString": "#,##0", "summarizeBy": "sum"}),
                ("avg_daily_pickups", "double", {"formatString": "#,##0.0"}),
                ("pickup_dropoff_ratio", "double", {"formatString": "0.00"}),
                ("avg_trip_distance", "double", {"formatString": "0.00"}),
                ("avg_tip_pct", "double", {"formatString": "0.0"}),
                ("weekday_rush_share", "double", {"formatString": "0.0"}),
                ("late_night_weekend_share", "double", {"formatString": "0.0"}),
                ("z_avg_daily_pickups", "double", {"formatString": "0.00"}),
                ("z_pickup_dropoff_ratio", "double", {"formatString": "0.00"}),
                ("z_avg_trip_distance", "double", {"formatString": "0.00"}),
                ("z_avg_tip_pct", "double", {"formatString": "0.00"}),
                ("z_weekday_rush_share", "double", {"formatString": "0.00"}),
                ("z_late_night_weekend_share", "double", {"formatString": "0.00"}),
                ("algorithm", "string", {}),
                ("cluster_id", "string", {}),
                ("zone_group", "string", {}),
                ("cluster_label", "string", {"sortByColumn": "cluster_sort_order"}),
                ("cluster_code", "int64", {"formatString": "0"}),
                ("cluster_sort_order", "int64", {"isHidden": True, "formatString": "0"}),
            ],
        ),
        (
            "gold_cluster_centroids",
            "gold_cluster_centroids.parquet",
            [
                ("time_period", "string", {}),
                ("algorithm", "string", {}),
                ("cluster_id", "string", {"sortByColumn": "cluster_sort_order"}),
                ("zone_group", "string", {}),
                ("zone_count", "int64", {"formatString": "0", "summarizeBy": "sum"}),
                ("total_pickups", "int64", {"formatString": "#,##0", "summarizeBy": "sum"}),
                ("pickup_share_pct", "double", {"formatString": "0.0"}),
                ("key_characteristics", "string", {}),
                ("peak_window", "string", {}),
                ("dispatch_strategy", "string", {}),
                ("raw_avg_daily_pickups", "double", {"formatString": "#,##0.0"}),
                ("z_avg_daily_pickups", "double", {"formatString": "0.00"}),
                ("raw_pickup_dropoff_ratio", "double", {"formatString": "0.00"}),
                ("z_pickup_dropoff_ratio", "double", {"formatString": "0.00"}),
                ("raw_avg_trip_distance", "double", {"formatString": "0.00"}),
                ("z_avg_trip_distance", "double", {"formatString": "0.00"}),
                ("raw_avg_tip_pct", "double", {"formatString": "0.0"}),
                ("z_avg_tip_pct", "double", {"formatString": "0.00"}),
                ("raw_weekday_rush_share", "double", {"formatString": "0.0"}),
                ("z_weekday_rush_share", "double", {"formatString": "0.00"}),
                ("raw_late_night_weekend_share", "double", {"formatString": "0.0"}),
                ("z_late_night_weekend_share", "double", {"formatString": "0.00"}),
                ("cluster_label", "string", {"sortByColumn": "cluster_sort_order"}),
                ("cluster_sort_order", "int64", {"isHidden": True, "formatString": "0"}),
            ],
        ),
        (
            "gold_cluster_profile_long",
            "gold_cluster_profile_long.parquet",
            [
                ("time_period", "string", {}),
                ("algorithm", "string", {}),
                ("cluster_id", "string", {}),
                ("zone_group", "string", {}),
                ("cluster_label", "string", {"sortByColumn": "cluster_sort_order"}),
                ("feature_key", "string", {}),
                ("feature_label", "string", {}),
                ("feature_order", "int64", {"formatString": "0"}),
                ("z_score", "double", {"formatString": "+0.00;-0.00;0.00"}),
                ("raw_mean", "double", {"formatString": "#,##0.00"}),
                ("cluster_sort_order", "int64", {"isHidden": True, "formatString": "0"}),
            ],
        ),
        (
            "gold_cluster_kpis",
            "gold_cluster_kpis.parquet",
            [
                ("time_period", "string", {}),
                ("period_type", "string", {}),
                ("algorithm", "string", {}),
                ("chosen_k", "int64", {"formatString": "0"}),
                ("noise_zones", "int64", {"formatString": "0"}),
                ("total_zones", "int64", {"formatString": "0"}),
                ("silhouette_score", "double", {"formatString": "0.000"}),
                ("within_cluster_sse", "double", {"formatString": "#,##0.00"}),
                ("total_cleaned_pickups", "int64", {"formatString": "#,##0", "summarizeBy": "sum"}),
                ("dbscan_eps", "double", {"formatString": "0.00"}),
                ("dbscan_min_samples", "double", {"formatString": "0"}),
            ],
        ),
        (
            "gold_cluster_elbow",
            "gold_cluster_elbow.parquet",
            [
                ("time_period", "string", {}),
                ("k", "int64", {"formatString": "0"}),
                ("inertia", "double", {"formatString": "#,##0.0"}),
                ("silhouette_score", "double", {"formatString": "0.000"}),
            ],
        ),
        (
            "gold_cluster_hourly_profile",
            "gold_cluster_hourly_profile.parquet",
            [
                ("algorithm", "string", {}),
                ("cluster_id", "string", {}),
                ("zone_group", "string", {}),
                ("cluster_label", "string", {"sortByColumn": "cluster_sort_order"}),
                ("hour_of_day", "int64", {"formatString": "0"}),
                ("pickups", "int64", {"formatString": "#,##0", "summarizeBy": "sum"}),
                ("time_period", "string", {}),
                ("hourly_share_pct", "double", {"formatString": "0.00"}),
                ("cluster_sort_order", "int64", {"isHidden": True, "formatString": "0"}),
            ],
        ),
    ]

    for t_name, pq_file, cols in table_specs:
        write_text(tables_dir / f"{t_name}.tmdl", build_table_tmdl(t_name, pq_file, cols))

    write_text(tables_dir / "_Measures.tmdl", build_measures_tmdl())

    # Star schema relationships (single-direction Many-to-One)
    rels: List[Tuple[str, str, str, str]] = [
        ("gold_cluster_zone_assignments", "time_period", "dim_cluster_period", "time_period"),
        ("gold_cluster_centroids", "time_period", "dim_cluster_period", "time_period"),
        ("gold_cluster_profile_long", "time_period", "dim_cluster_period", "time_period"),
        ("gold_cluster_kpis", "time_period", "dim_cluster_period", "time_period"),
        ("gold_cluster_elbow", "time_period", "dim_cluster_period", "time_period"),
        ("gold_cluster_hourly_profile", "time_period", "dim_cluster_period", "time_period"),
        ("gold_cluster_zone_assignments", "algorithm", "dim_cluster_algorithm", "algorithm"),
        ("gold_cluster_centroids", "algorithm", "dim_cluster_algorithm", "algorithm"),
        ("gold_cluster_profile_long", "algorithm", "dim_cluster_algorithm", "algorithm"),
        ("gold_cluster_kpis", "algorithm", "dim_cluster_algorithm", "algorithm"),
        ("gold_cluster_hourly_profile", "algorithm", "dim_cluster_algorithm", "algorithm"),
        ("gold_cluster_zone_assignments", "location_id", "dim_cluster_zone", "location_id"),
        ("gold_cluster_profile_long", "feature_key", "dim_cluster_feature", "feature_key"),
    ]
    rel_lines: List[str] = []
    for from_t, from_c, to_t, to_c in rels:
        rel_id = det_uuid(f"rel:{from_t}.{from_c}->{to_t}.{to_c}")
        rel_lines.append(f"relationship {rel_id}")
        rel_lines.append(f"\tfromColumn: {from_t}.{from_c}")
        rel_lines.append(f"\ttoColumn: {to_t}.{to_c}")
        rel_lines.append("")
    write_text(def_dir / "relationships.tmdl", "\n".join(rel_lines))

    all_tables = [t[0] for t in table_specs] + ["_Measures"]
    model_lines = [
        "model Model",
        "\tculture: en-US",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
        "\tannotation PBI_QueryOrder = " + json.dumps(["pClusterGoldFolderPath"] + all_tables),
        "",
        "\tannotation __PBI_TimeIntelligenceEnabled = 1",
        "",
        "\tannotation PBIDesktopVersion = 2.139.0.0",
        "",
    ]
    for t in all_tables:
        model_lines.append(f"ref table {t}")
    model_lines.append("")
    write_text(def_dir / "model.tmdl", "\n".join(model_lines))
    logger.info("Generated SemanticModel (TMDL) at %s", SM_DIR)


# ==============================================================================
# 2. REPORT (PBIR 2.0.0) GENERATION
# ==============================================================================
def col_field(entity: str, prop: str) -> Dict[str, Any]:
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def meas_field(prop: str) -> Dict[str, Any]:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": prop}}


def col_proj(entity: str, prop: str, display: str | None = None, active: bool = False) -> Dict[str, Any]:
    p: Dict[str, Any] = {
        "field": col_field(entity, prop),
        "queryRef": f"{entity}.{prop}",
        "nativeQueryRef": display or prop,
    }
    if active:
        p["active"] = True
    if display:
        p["displayName"] = display
    return p


def meas_proj(prop: str, display: str | None = None) -> Dict[str, Any]:
    p: Dict[str, Any] = {
        "field": meas_field(prop),
        "queryRef": f"_Measures.{prop}",
        "nativeQueryRef": display or prop,
    }
    if display:
        p["displayName"] = display
    return p


def literal(val: str) -> Dict[str, Any]:
    return {"expr": {"Literal": {"Value": val}}}


def cat_in_filter(entity: str, prop: str, literal_value: str) -> Dict[str, Any]:
    """Builds a Power BI categorical single-value IN filter (used for default slicer selection)."""
    alias = entity[0].lower()
    return {
        "filter": {
            "Version": 2,
            "From": [{"Name": alias, "Entity": entity, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [
                                {"Column": {"Expression": {"SourceRef": {"Source": alias}}, "Property": prop}}
                            ],
                            "Values": [[literal(literal_value)["expr"]]],
                        }
                    }
                }
            ],
        }
    }


def make_visual_base(
    key: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    visual_type: str,
) -> Dict[str, Any]:
    return {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.15.0/schema.json",
        "name": det_hex_id(key),
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": visual_type,
            "drillFilterOtherVisuals": True,
        },
    }


def make_dropdown_slicer(
    key: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    entity: str,
    prop: str,
    header_text: str,
    single_select: bool = False,
    default_literal: str | None = None,
    sync_group: str | None = None,
) -> Dict[str, Any]:
    v = make_visual_base(key, x, y, w, h, z, "slicer")
    general_props: Dict[str, Any] = {"orientation": literal("1D")}
    if default_literal is not None:
        general_props["filter"] = cat_in_filter(entity, prop, default_literal)

    objects: Dict[str, Any] = {
        "data": [{"properties": {"mode": literal("'Dropdown'")}}],
        "general": [{"properties": general_props}],
        "dropdown": [{"properties": {"accentBarShow": literal("false"), "borderRadius": literal("10L")}}],
        "header": [{"properties": {"text": literal(f"'{header_text}'"), "textSize": literal("14D")}}],
        "items": [{"properties": {"textSize": literal("14D")}}],
    }
    if single_select:
        objects["selection"] = [
            {
                "properties": {
                    "singleSelect": literal("true"),
                    "strictSingleSelect": literal("true"),
                    "selectAllCheckboxEnabled": literal("false"),
                }
            }
        ]

    v["visual"]["query"] = {"queryState": {"Values": {"projections": [col_proj(entity, prop, active=True)]}}}
    v["visual"]["objects"] = objects
    v["visual"]["visualContainerObjects"] = {"padding": [{"properties": {"top": literal("6D")}}]}
    if sync_group:
        v["visual"]["syncGroup"] = {"groupName": sync_group, "fieldChanges": True, "filterChanges": True}
    return v


def make_tile_slicer(
    key: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    entity: str,
    prop: str,
    title_text: str,
    default_literal: str,
    sync_group: str | None = None,
) -> Dict[str, Any]:
    v = make_visual_base(key, x, y, w, h, z, "advancedSlicerVisual")
    v["visual"]["query"] = {"queryState": {"Values": {"projections": [col_proj(entity, prop)]}}}
    v["visual"]["objects"] = {
        "general": [{"properties": {"filter": cat_in_filter(entity, prop, default_literal)}}],
        "layout": [
            {
                "properties": {
                    "rowCount": literal("1L"),
                    "columnCount": literal("2L"),
                    "autoGrid": literal("true"),
                    "cellPadding": literal("6L"),
                }
            }
        ],
        "selection": [{"properties": {"singleSelect": literal("true")}}],
        "value": [{"properties": {"fontSize": literal("14D"), "bold": literal("true")}, "selector": {"id": "default"}}],
        "selectionIcon": [{"properties": {"show": literal("false")}}],
        "shapeCustomRectangle": [{"properties": {"rectangleRoundedCurve": literal("10L")}, "selector": {"id": "default"}}],
        "outline": [{"properties": {"show": literal("true")}, "selector": {"id": "default"}}],
        "fillCustom": [{"properties": {"show": literal("true")}, "selector": {"id": "default"}}],
        "padding": [{"properties": {"topMargin": literal("6L")}, "selector": {"id": "default"}}],
    }
    v["visual"]["visualContainerObjects"] = {
        "title": [{"properties": {"text": literal(f"'{title_text}'"), "fontSize": literal("14D"), "titleWrap": literal("true")}}],
        "padding": [{"properties": {"top": literal("6D"), "left": literal("4D"), "right": literal("4D")}}],
        "spacing": [{"properties": {"spaceAbovePlotArea": literal("3D")}}],
    }
    if sync_group:
        v["visual"]["syncGroup"] = {"groupName": sync_group, "fieldChanges": True, "filterChanges": True}
    return v


def make_textbox(key: str, x: float, y: float, w: float, h: float, z: int, text: str, font_pt: str = "18pt") -> Dict[str, Any]:
    v = make_visual_base(key, x, y, w, h, z, "textbox")
    v["visual"]["objects"] = {
        "general": [
            {
                "properties": {
                    "paragraphs": [
                        {
                            "textRuns": [{"value": text, "textStyle": {"fontWeight": "bold", "fontSize": font_pt}}],
                            "horizontalTextAlignment": "left",
                        }
                    ]
                }
            }
        ]
    }
    return v


def make_card(
    key: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    measure_names: List[str],
    rows: int,
    cols: int,
    font_size: str = "18D",
    show_label: bool = True,
    style: str = "'Cards'",
) -> Dict[str, Any]:
    v = make_visual_base(key, x, y, w, h, z, "cardVisual")
    v["visual"]["query"] = {"queryState": {"Data": {"projections": [meas_proj(m) for m in measure_names]}}}
    v["visual"]["objects"] = {
        "layout": [
            {
                "properties": {
                    "style": literal(style),
                    "orientation": literal("0D"),
                    "rowCount": literal(f"{rows}L"),
                    "columnCount": literal(f"{cols}L"),
                    "autoGrid": literal("true"),
                }
            }
        ],
        "label": [{"properties": {"show": literal("true" if show_label else "false"), "fontSize": literal("11D")}, "selector": {"id": "default"}}],
        "value": [{"properties": {"fontSize": literal(font_size), "bold": literal("true"), "textWrap": literal("true")}, "selector": {"id": "default"}}],
    }
    return v


def make_shape_map(
    key: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
) -> Dict[str, Any]:
    v = make_visual_base(key, x, y, w, h, z, "shapeMap")
    v["visual"]["query"] = {
        "queryState": {
            "Category": {"projections": [col_proj("dim_cluster_zone", "location_id", "Zone")]},
            "Series": {"projections": [col_proj("gold_cluster_zone_assignments", "cluster_label", "Cluster")]},
        },
        "sortDefinition": {
            "sort": [{"field": col_field("gold_cluster_zone_assignments", "cluster_label"), "direction": "Ascending"}],
        },
    }
    v["visual"]["objects"] = {
        "shape": [
            {
                "properties": {
                    "datasourceType": literal("'file_upload'"),
                    "map": {
                        "geoJson": {
                            "type": literal("'packaged'"),
                            "name": literal("'nyc_taxi_zones.topojson'"),
                            "content": {
                                "expr": {
                                    "ResourcePackageItem": {
                                        "PackageName": "RegisteredResources",
                                        "PackageType": 1,
                                        "ItemName": TOPOJSON_FILE,
                                    }
                                }
                            },
                        },
                    },
                    "projectionEnum": literal("'albersUsa'"),
                }
            }
        ],
        "zoom": [
            {
                "properties": {
                    "autoZoom": literal("false"),
                    "selectionZoom": literal("false"),
                    "manualZoom": literal("false"),
                }
            }
        ],
        "legend": [
            {
                "properties": {
                    "show": literal("true"),
                    "position": literal("'Top'"),
                    "showTitle": literal("false"),
                    "fontSize": literal("12D"),
                }
            }
        ],
    }
    v["visual"]["visualContainerObjects"] = {
        "visualTooltip": [{"properties": {"show": literal("true"), "type": literal("'ReportPage'"), "section": literal(f"'{PAGE_TOOLTIP_ID}'")}}],
        "title": [{"properties": {"show": literal("true"), "text": literal("'NYC TAXI ZONE CLUSTERS MAP'"), "fontSize": literal("13D")}}],
        "subTitle": [{"properties": {"show": literal("false")}}],
        "padding": [{"properties": {"top": literal("10D"), "left": literal("12D"), "right": literal("8D"), "bottom": literal("8D")}}],
        "spacing": [{"properties": {"spaceAboveSubtitle": literal("0D"), "spaceAbovePlotArea": literal("0D")}}],
    }
    v["filterConfig"] = {
        "filters": [
            {
                "name": det_hex_id(f"{key}:has_geom"),
                "field": col_field("dim_cluster_zone", "has_geometry"),
                "type": "Categorical",
                "filter": cat_in_filter("dim_cluster_zone", "has_geometry", "true")["filter"],
                "howCreated": "User",
            }
        ]
    }
    return v


def make_line_chart(
    key: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    title: str,
    cat_entity: str,
    cat_prop: str,
    y_measure: str,
    series_entity: str | None = None,
    series_prop: str | None = None,
    tooltip_page_id: str | None = None,
    subtitle: str | None = None,
) -> Dict[str, Any]:
    v = make_visual_base(key, x, y, w, h, z, "lineChart")
    qstate: Dict[str, Any] = {
        "Category": {"projections": [col_proj(cat_entity, cat_prop, active=True)]},
        "Y": {"projections": [meas_proj(y_measure)]},
    }
    if series_entity and series_prop:
        qstate["Series"] = {"projections": [col_proj(series_entity, series_prop, "Cluster")]}

    sort_items: List[Dict[str, Any]] = [{"field": col_field(cat_entity, cat_prop), "direction": "Ascending"}]

    v["visual"]["query"] = {
        "queryState": qstate,
        "sortDefinition": {
            "sort": sort_items,
        },
    }
    v["visual"]["objects"] = {
        "legend": [{"properties": {"show": literal("true" if series_prop else "false"), "position": literal("'Top'"), "showTitle": literal("false"), "fontSize": literal("11D")}}],
        "categoryAxis": [{"properties": {"show": literal("true"), "showAxisTitle": literal("false"), "maxMarginFactor": literal("40L")}}],
        "valueAxis": [{"properties": {"show": literal("true"), "roundRange": literal("true")}}],
    }
    safe_title = title.replace("'", "''")
    if subtitle:
        safe_subtitle = subtitle.replace("'", "''")
        sub_props: Dict[str, Any] = {"show": literal("true"), "text": literal(f"'{safe_subtitle}'"), "fontSize": literal("10D")}
    else:
        sub_props = {"show": literal("false")}
    vco: Dict[str, Any] = {
        "title": [{"properties": {"show": literal("true"), "text": literal(f"'{safe_title}'"), "fontSize": literal("13D")}}],
        "subTitle": [{"properties": sub_props}],
        "spacing": [{"properties": {"spaceAbovePlotArea": literal("0D")}}],
        "padding": [{"properties": {"top": literal("10D"), "left": literal("12D"), "right": literal("12D"), "bottom": literal("8D")}}],
    }
    if tooltip_page_id:
        vco["visualTooltip"] = [{"properties": {"section": literal(f"'{tooltip_page_id}'")}}]
    v["visual"]["visualContainerObjects"] = vco
    return v


def make_bar_chart(
    key: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    title: str,
    cat_entity: str,
    cat_prop: str,
    y_measure: str,
) -> Dict[str, Any]:
    v = make_visual_base(key, x, y, w, h, z, "clusteredBarChart")
    v["visual"]["query"] = {
        "queryState": {
            "Category": {"projections": [col_proj(cat_entity, cat_prop, active=True)]},
            "Y": {"projections": [meas_proj(y_measure)]},
        },
        "sortDefinition": {
            "sort": [{"field": meas_field(y_measure), "direction": "Descending"}],
            "isDefaultSort": True,
        },
    }
    v["visual"]["objects"] = {
        "labels": [{"properties": {"show": literal("true")}}],
        "categoryAxis": [{"properties": {"show": literal("true"), "showAxisTitle": literal("false"), "fontSize": literal("10D")}}],
        "valueAxis": [{"properties": {"show": literal("true"), "showAxisTitle": literal("false"), "roundRange": literal("true")}}],
    }
    v["visual"]["visualContainerObjects"] = {
        "title": [{"properties": {"show": literal("true"), "text": literal(f"'{title}'"), "fontSize": literal("13D")}}],
        "subTitle": [{"properties": {"show": literal("false")}}],
        "padding": [{"properties": {"top": literal("10D"), "left": literal("12D"), "right": literal("12D"), "bottom": literal("8D")}}],
    }
    return v


def make_table(
    key: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    title: str,
    projections: List[Dict[str, Any]],
    sort_field: Dict[str, Any],
    sort_dir: str = "Ascending",
    col_widths: Dict[str, int] | None = None,
    total_label: str | None = None,
    left_align_refs: List[str] | None = None,
    value_font_size: str = "11D",
    word_wrap: bool = True,
    show_title: bool = True,
) -> Dict[str, Any]:
    v = make_visual_base(key, x, y, w, h, z, "tableEx")
    v["visual"]["query"] = {
        "queryState": {"Values": {"projections": projections}},
        "sortDefinition": {"sort": [{"field": sort_field, "direction": sort_dir}]},
    }
    objects: Dict[str, Any] = {}
    if col_widths:
        objects["columnHeaders"] = [
            {
                "properties": {
                    "autoSizeColumnWidth": literal("false"),
                    "fontSize": literal("12D"),
                    "wordWrap": literal("true" if word_wrap else "false"),
                }
            }
        ]
        objects["values"] = [
            {
                "properties": {
                    "fontSize": literal(value_font_size),
                    "wordWrap": literal("true" if word_wrap else "false"),
                }
            }
        ]
        objects["columnWidth"] = [
            {
                "properties": {"value": literal(f"{col_widths[proj['queryRef']]}D")},
                "selector": {"metadata": proj["queryRef"]},
            }
            for proj in projections
            if proj["queryRef"] in col_widths
        ]
    if total_label is not None:
        if total_label == "":
            objects["total"] = [{"properties": {"totals": literal("false")}}]
        else:
            objects["total"] = [{"properties": {"totals": literal("true"), "label": literal(f"'{total_label}'")}}]
    if left_align_refs:
        objects["columnFormatting"] = [
            {
                "properties": {"alignment": literal("'left'")},
                "selector": {"metadata": ref},
            }
            for ref in left_align_refs
        ]
    if objects:
        v["visual"]["objects"] = objects
    v["visual"]["visualContainerObjects"] = {
        "title": [{"properties": {"show": literal("true" if show_title else "false"), "text": literal(f"'{title}'"), "fontSize": literal("13D")}}],
        "padding": [{"properties": {"top": literal("10D" if show_title else "4D"), "left": literal("12D" if show_title else "6D"), "right": literal("12D" if show_title else "6D"), "bottom": literal("8D" if show_title else "4D")}}],
        "spacing": [{"properties": {"spaceAboveSubtitle": literal("0D"), "spaceAbovePlotArea": literal("0D")}}],
    }
    return v


def write_page(page_id: str, page_json: Dict[str, Any], visuals: List[Dict[str, Any]]) -> None:
    page_dir = RPT_DIR / "definition" / "pages" / page_id
    write_json(page_dir / "page.json", page_json)
    for vis in visuals:
        write_json(page_dir / "visuals" / vis["name"] / "visual.json", vis)


def extract_and_customize_resources() -> None:
    """Copies BaseTheme, TopoJSON, and customized cluster theme from Backup_v1.pbix."""
    if not BACKUP_PBIX_PATH.exists():
        raise FileNotFoundError(f"Missing reference PBIX at {BACKUP_PBIX_PATH}")

    shared_dir = RPT_DIR / "StaticResources" / "SharedResources" / "BaseThemes"
    reg_dir = RPT_DIR / "StaticResources" / "RegisteredResources"
    shared_dir.mkdir(parents=True, exist_ok=True)
    reg_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(BACKUP_PBIX_PATH, "r") as zf:
        (shared_dir / BASE_THEME_FILE).write_bytes(
            zf.read(f"Report/StaticResources/SharedResources/BaseThemes/{BASE_THEME_FILE}")
        )
        (reg_dir / TOPOJSON_FILE).write_bytes(
            zf.read(f"Report/StaticResources/RegisteredResources/{TOPOJSON_FILE}")
        )
        theme_obj = json.loads(
            zf.read(f"Report/StaticResources/RegisteredResources/{CUSTOM_THEME_FILE}").decode("utf-8")
        )

    cluster_palette = ["#4361EE", "#F97316", "#9333EA", "#22C55E", "#64748B", "#0284C7", "#10B981", "#6366F1"]
    theme_obj["name"] = "NYC TLC Zone Cluster Light"
    theme_obj["dataColors"] = cluster_palette + theme_obj["dataColors"][len(cluster_palette) :]
    write_json(reg_dir / CUSTOM_THEME_FILE, theme_obj)


def write_report() -> None:
    """Writes the complete PBIR 2.0.0 Report folder for `NYC_TLC_Zone_Cluster`."""
    if RPT_DIR.exists():
        shutil.rmtree(RPT_DIR)

    extract_and_customize_resources()

    write_json(
        RPT_DIR / ".platform",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": "Report", "displayName": PROJECT_NAME},
            "config": {"version": "2.0", "logicalId": det_uuid("platform:Report")},
        },
    )

    write_json(
        RPT_DIR / "definition.pbir",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
            "version": "4.0",
            "datasetReference": {"byPath": {"path": f"../{PROJECT_NAME}.SemanticModel"}},
        },
    )

    def_dir = RPT_DIR / "definition"
    write_json(
        def_dir / "version.json",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
            "version": "2.0.0",
        },
    )

    write_json(
        def_dir / "report.json",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.4.0/schema.json",
            "themeCollection": {
                "baseTheme": {
                    "name": BASE_THEME_NAME,
                    "reportVersionAtImport": {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"},
                    "type": "SharedResources",
                },
                "customTheme": {
                    "name": CUSTOM_THEME_FILE,
                    "reportVersionAtImport": {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"},
                    "type": "RegisteredResources",
                },
            },
            "objects": {
                "section": [{"properties": {"verticalAlignment": literal("'Top'")}}],
                "outspacePane": [{"properties": {"expanded": literal("false")}}],
            },
            "resourcePackages": [
                {
                    "name": "SharedResources",
                    "type": "SharedResources",
                    "items": [{"name": BASE_THEME_NAME, "path": f"BaseThemes/{BASE_THEME_FILE}", "type": "BaseTheme"}],
                },
                {
                    "name": "RegisteredResources",
                    "type": "RegisteredResources",
                    "items": [
                        {"name": TOPOJSON_FILE, "path": TOPOJSON_FILE, "type": "ShapeMap"},
                        {"name": CUSTOM_THEME_FILE, "path": CUSTOM_THEME_FILE, "type": "CustomTheme"},
                    ],
                },
            ],
            "settings": {
                "useStylableVisualContainerHeader": True,
                "exportDataMode": "AllowSummarized",
                "defaultDrillFilterOtherVisuals": True,
                "allowChangeFilterTypes": True,
                "useEnhancedTooltips": True,
                "filterPaneHiddenInEditMode": True,
                "useDefaultAggregateDisplayName": True,
            },
            "linguisticSchemaSyncVersion": 2,
        },
    )

    write_json(
        def_dir / "pages" / "pages.json",
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
            "pageOrder": [PAGE_SPATIAL_ID, PAGE_PROFILES_ID, PAGE_TOOLTIP_ID],
            "activePageName": PAGE_SPATIAL_ID,
        },
    )

    def shared_filter_bar(prefix: str, include_metric: bool = True) -> List[Dict[str, Any]]:
        if not include_metric:
            return [
                make_dropdown_slicer(
                    f"{prefix}_slicer_boro", 892, 0, 326, 96, 10000,
                    "dim_cluster_zone", "borough", "Borough",
                    single_select=False, sync_group="sg_borough",
                ),
                make_dropdown_slicer(
                    f"{prefix}_slicer_period", 1230, 0, 344, 96, 11000,
                    "dim_cluster_period", "time_period", "Time Period",
                    single_select=True, default_literal="'Full Year 2025'", sync_group="sg_period",
                ),
                make_tile_slicer(
                    f"{prefix}_slicer_algo", 1586, 0, 334, 96, 12000,
                    "dim_cluster_algorithm", "algorithm", "Algorithm",
                    default_literal="'K-Means'", sync_group="sg_algo",
                ),
            ]
        return [
            make_dropdown_slicer(
                f"{prefix}_slicer_boro", 740, 0, 260, 96, 10000,
                "dim_cluster_zone", "borough", "Borough",
                single_select=False, sync_group="sg_borough",
            ),
            make_dropdown_slicer(
                f"{prefix}_slicer_period", 1012, 0, 285, 96, 11000,
                "dim_cluster_period", "time_period", "Time Period",
                single_select=True, default_literal="'Full Year 2025'", sync_group="sg_period",
            ),
            make_dropdown_slicer(
                f"{prefix}_slicer_metric", 1309, 0, 315, 96, 12000,
                "dim_metric_selector", "metric_label", "Metric",
                single_select=True, default_literal="'Cluster Assignment'", sync_group="sg_metric",
            ),
            make_tile_slicer(
                f"{prefix}_slicer_algo", 1636, 0, 284, 96, 13000,
                "dim_cluster_algorithm", "algorithm", "Algorithm",
                default_literal="'K-Means'", sync_group="sg_algo",
            ),
        ]

    # --------------------------------------------------------------------------
    # PAGE 1: Spatial Segmentation (Choropleth Map + KPIs + Zone Rank)
    # --------------------------------------------------------------------------
    page1_visuals: List[Dict[str, Any]] = [
        make_textbox("p1_title", 0, 0, 728, 46, 1000, "NYC TLC MOBILITY | ZONE CLUSTER OUTLOOK", font_pt="18pt"),
        make_card("p1_banner", 0, 48, 728, 48, 2000, ["Active Scope Banner"], rows=1, cols=1, font_size="11D", show_label=False),
        *shared_filter_bar("p1"),
        make_card(
            "p1_kpis", 0, 104, 1920, 108, 3000,
            ["Chosen Clusters (K)", "Silhouette Score", "Within-Cluster SSE"],
            rows=1, cols=3, font_size="24D", show_label=True,
        ),
        make_shape_map("p1_map", 0, 222, 1150, 858, 4000),
        make_bar_chart(
            "p1_zone_rank", 1162, 222, 758, 858, 5000,
            "TOP TAXI ZONES BY SELECTED METRIC",
            "dim_cluster_zone", "zone_name", "Selected Map Metric",
        ),
    ]
    write_page(
        PAGE_SPATIAL_ID,
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
            "name": PAGE_SPATIAL_ID,
            "displayName": "Spatial Segmentation",
            "displayOption": "FitToPage",
            "height": 1080,
            "width": 1920,
        },
        page1_visuals,
    )

    # --------------------------------------------------------------------------
    # PAGE 2: Profiles & Fleet Ops (Centroids + 24h Rhythm + Ops & Zone Tables)
    # --------------------------------------------------------------------------
    page2_visuals: List[Dict[str, Any]] = [
        make_textbox("p2_title", 0, 0, 880, 46, 1000, "NYC TLC MOBILITY | BEHAVIORAL PROFILES & FLEET OPS", font_pt="18pt"),
        make_card("p2_banner", 0, 48, 880, 48, 2000, ["Active Scope Banner"], rows=1, cols=1, font_size="11D", show_label=False),
        *shared_filter_bar("p2", include_metric=False),
        make_line_chart(
            "p2_profiles", 0, 106, 954, 424, 3000,
            "CLUSTER FEATURE COMPARISON",
            "dim_cluster_feature", "feature_label", "Centroid Z-Score",
            series_entity="gold_cluster_profile_long", series_prop="cluster_label",
            subtitle="0 = Average | Positive = Higher than average, Negative = Lower than average",
        ),
        make_line_chart(
            "p2_hourly", 966, 106, 954, 424, 4000,
            "SHARE OF DAILY PICKUPS BY HOUR OF DAY (0:00–23:00)",
            "gold_cluster_hourly_profile", "hour_of_day", "Hourly Share (%)",
            series_entity="gold_cluster_hourly_profile", series_prop="cluster_label",
            subtitle="% of each cluster's daily trips occurring in each hour (each line totals 100%)",
        ),
        make_table(
            "p2_ops_table", 0, 542, 1920, 236, 5000,
            "RECOMMENDED FLEET DISPATCH BY CLUSTER",
            projections=[
                col_proj("gold_cluster_centroids", "cluster_id", "Cluster"),
                col_proj("gold_cluster_centroids", "zone_group", "Zone Group"),
                meas_proj("Ops Zones", "Zones"),
                meas_proj("Ops Pickup Share (%)", "Pickup %"),
                col_proj("gold_cluster_centroids", "key_characteristics", "Key Characteristics"),
                col_proj("gold_cluster_centroids", "peak_window", "Peak Window"),
                col_proj("gold_cluster_centroids", "dispatch_strategy", "Dispatch Strategy"),
            ],
            sort_field=col_field("gold_cluster_centroids", "cluster_id"),
            sort_dir="Ascending",
            col_widths={
                "gold_cluster_centroids.cluster_id": 70,
                "gold_cluster_centroids.zone_group": 196,
                "_Measures.Ops Zones": 64,
                "_Measures.Ops Pickup Share (%)": 94,
                "gold_cluster_centroids.key_characteristics": 535,
                "gold_cluster_centroids.peak_window": 282,
                "gold_cluster_centroids.dispatch_strategy": 635,
            },
            left_align_refs=[
                "gold_cluster_centroids.cluster_id",
                "gold_cluster_centroids.zone_group",
                "gold_cluster_centroids.key_characteristics",
                "gold_cluster_centroids.peak_window",
                "gold_cluster_centroids.dispatch_strategy",
            ],
            value_font_size="10D",
            word_wrap=False,
        ),
        make_table(
            "p2_zone_table", 0, 790, 1920, 290, 6000,
            "TAXI ZONE METRICS BREAKDOWN",
            projections=[
                col_proj("dim_cluster_zone", "location_id", "Zone ID"),
                col_proj("dim_cluster_zone", "borough", "Borough"),
                col_proj("dim_cluster_zone", "zone_name", "Zone Name"),
                col_proj("gold_cluster_zone_assignments", "cluster_label", "Assigned Cluster"),
                meas_proj("Avg Daily Pickups", "Avg Daily Pickups"),
                meas_proj("Pickup/Dropoff Ratio", "PU/DO Ratio"),
                meas_proj("Avg Trip Distance (km)", "Avg Dist (km)"),
                meas_proj("Avg Tip (%)", "Avg Tip (%)"),
                meas_proj("Weekday Rush Share (%)", "Weekday Rush (%)"),
                meas_proj("Late Night Weekend Share (%)", "Late Night Weekend (%)"),
            ],
            sort_field=meas_field("Avg Daily Pickups"),
            sort_dir="Descending",
            col_widths={
                "dim_cluster_zone.location_id": 96,
                "dim_cluster_zone.borough": 150,
                "dim_cluster_zone.zone_name": 300,
                "gold_cluster_zone_assignments.cluster_label": 250,
                "_Measures.Avg Daily Pickups": 185,
                "_Measures.Pickup/Dropoff Ratio": 155,
                "_Measures.Avg Trip Distance (km)": 165,
                "_Measures.Avg Tip (%)": 155,
                "_Measures.Weekday Rush Share (%)": 200,
                "_Measures.Late Night Weekend Share (%)": 220,
            },
            total_label="Average",
            left_align_refs=[
                "dim_cluster_zone.borough",
                "dim_cluster_zone.zone_name",
                "gold_cluster_zone_assignments.cluster_label",
            ],
        ),
    ]
    write_page(
        PAGE_PROFILES_ID,
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
            "name": PAGE_PROFILES_ID,
            "displayName": "Profiles & Fleet Ops",
            "displayOption": "FitToPage",
            "height": 1080,
            "width": 1920,
        },
        page2_visuals,
    )

    # --------------------------------------------------------------------------
    # HIDDEN HOVER TOOLTIP (TT_Cluster_Zone_Hover)
    # --------------------------------------------------------------------------
    tooltip_visuals: List[Dict[str, Any]] = [
        make_card("tt_header", 0, 0, 360, 84, 1000, ["Selected Zone Header"], rows=1, cols=1, font_size="12D", show_label=False),
        make_card(
            "tt_metrics", 0, 86, 360, 184, 2000,
            [
                "Avg Daily Pickups",
                "Pickup/Dropoff Ratio",
                "Avg Trip Distance (km)",
                "Avg Tip (%)",
                "Weekday Rush Share (%)",
                "Late Night Weekend Share (%)",
            ],
            rows=2, cols=3, font_size="12D", show_label=True,
        ),
    ]
    write_page(
        PAGE_TOOLTIP_ID,
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
            "name": PAGE_TOOLTIP_ID,
            "displayName": "TT_Cluster_Zone_Hover",
            "displayOption": "FitToPage",
            "height": 270,
            "width": 360,
            "type": "Tooltip",
            "visibility": "HiddenInViewMode",
        },
        tooltip_visuals,
    )
    logger.info("Generated PBIR 2.0.0 Report at %s", RPT_DIR)


def write_pbip_manifest() -> None:
    """Writes top-level `.pbip` manifest tying Report and SemanticModel together."""
    write_json(
        PBIP_FILE,
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
            "version": "1.0",
            "artifacts": [{"report": {"path": f"{PROJECT_NAME}.Report"}}],
            "settings": {"enableAutoRecovery": True},
        },
    )
    logger.info("Generated Power BI Project file: %s", PBIP_FILE)


def main() -> None:
    write_semantic_model()
    write_report()
    write_pbip_manifest()
    print(f">>> SUCCESS: Built Power BI Project at {PBIP_FILE} <<<")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build Power BI Project (.pbip) for Zone Cluster Outlook")
    parser.parse_args()
    main()
