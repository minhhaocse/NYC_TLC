"""Power BI Project (.pbip + TMDL + PBIR) Generator & Validator for Q4 Demand Forecast.

Preserves the teammate's existing Geographic Analysis page, TT_Zone_Hover tooltip,
bookmarks, and theme verbatim from `dashboards/geographic/NYC_TLC_Geographic_Backup_v1.pbix`
(without modifying that .pbix file), and adds two brand-new separate report tabs:
  1. `Q4 Demand Forecast`   (Forecast trajectory + P10/P90 + Map + Model vs Baseline MAE)
  2. `Q4 Fleet & Risk Ops`  (Little's Law shift capacity + Risk Quadrant + Action Playbook + What-If Shock)
plus a dedicated hover tooltip (`TT_Forecast_Zone`) and an isolated `_Forecast_Measures` table.

Usage:
  python -m src.forecast.build_powerbi_q4_project --verify
"""

from __future__ import annotations

import argparse
import json
import shutil
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from src.config import GOLD_DIR, PROJECT_ROOT

DASHBOARDS_DIR = PROJECT_ROOT / "dashboards"
FORECAST_DASHBOARD_DIR = DASHBOARDS_DIR / "forecast"
BACKUP_PBIX_PATH = DASHBOARDS_DIR / "geographic" / "NYC_TLC_Geographic_Backup_v1.pbix"
POWERBI_GOLD_DIR = GOLD_DIR / "powerbi"

PROJECT_NAME = "NYC_TLC_Dashboard"
PBIP_PATH = FORECAST_DASHBOARD_DIR / f"{PROJECT_NAME}.pbip"
SM_DIR = FORECAST_DASHBOARD_DIR / f"{PROJECT_NAME}.SemanticModel"
REPORT_DIR = FORECAST_DASHBOARD_DIR / f"{PROJECT_NAME}.Report"


def det_uuid(seed: str) -> str:
    """Returns a deterministic UUIDv5 string so repeated runs produce stable diffs."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"nyctlc.q4.{seed}"))


def tmdl_indent(text: str, tabs: int = 1) -> str:
    prefix = "\t" * tabs
    return "\n".join(prefix + line if line else "" for line in text.splitlines())


def format_m_path_expr(parquet_filename: str) -> str:
    return (
        "let\n"
        f'\tSource = Parquet.Document(File.Contents(pGoldFolderPath & "\\{parquet_filename}"))\n'
        "in\n"
        "\tSource"
    )


# ---------------------------------------------------------------------------
# TMDL Table Definitions
# ---------------------------------------------------------------------------

def quote_tmdl_id(name: str) -> str:
    """Single-quotes a TMDL identifier when it contains spaces or special characters."""
    if not name.isidentifier() or any(ch in name for ch in (" ", "%", "-", "(", ")", "/", ".", "'")):
        escaped = name.replace("'", "''")
        return f"'{escaped}'"
    return name


def build_table_tmdl(
    name: str,
    columns: List[Dict[str, Any]],
    m_expr: str | None = None,
    dax_table_expr: str | None = None,
    measures: List[Dict[str, str]] | None = None,
    calculated_columns: List[Dict[str, str]] | None = None,
) -> str:
    """Renders a clean tab-indented TMDL table definition."""
    qname = quote_tmdl_id(name)
    lines: List[str] = [f"table {qname}", f"\tlineageTag: {det_uuid('tbl:' + name)}", ""]

    if measures:
        for m in measures:
            m_name = m["name"]
            mq = quote_tmdl_id(m_name)
            expr = m["expression"].strip()
            if "\n" in expr:
                lines.append(f"\tmeasure {mq} =")
                lines.append(tmdl_indent(expr, 3))
            else:
                lines.append(f"\tmeasure {mq} = {expr}")
            if m.get("formatString"):
                lines.append(f'\t\tformatString: {m["formatString"]}')
            if m.get("displayFolder"):
                lines.append(f'\t\tdisplayFolder: {m["displayFolder"]}')
            lines.append(f"\t\tlineageTag: {det_uuid('meas:' + name + '.' + m_name)}")
            lines.append("")

    for col in columns:
        cname = col["name"]
        cq = quote_tmdl_id(cname)
        lines.append(f"\tcolumn {cq}")
        lines.append(f"\t\tdataType: {col['dataType']}")
        if col.get("formatString"):
            lines.append(f"\t\tformatString: {col['formatString']}")
        lines.append(f"\t\tlineageTag: {det_uuid('col:' + name + '.' + cname)}")
        lines.append(f"\t\tsummarizeBy: {col.get('summarizeBy', 'none')}")
        if col.get("sortByColumn"):
            lines.append(f"\t\tsortByColumn: {quote_tmdl_id(col['sortByColumn'])}")
        if col.get("isHidden"):
            lines.append("\t\tisHidden")
        lines.append(f"\t\tsourceColumn: {col.get('sourceColumn', cname)}")
        lines.append("")

    if calculated_columns:
        for cc in calculated_columns:
            cname = cc["name"]
            cq = quote_tmdl_id(cname)
            lines.append(f"\tcolumn {cq} = {cc['expression']}")
            lines.append(f"\t\tdataType: {cc['dataType']}")
            if cc.get("formatString"):
                lines.append(f"\t\tformatString: {cc['formatString']}")
            lines.append(f"\t\tlineageTag: {det_uuid('ccol:' + name + '.' + cname)}")
            lines.append(f"\t\tsummarizeBy: {cc.get('summarizeBy', 'none')}")
            lines.append("")

    if m_expr is not None:
        part_name = quote_tmdl_id(f"{name}-partition")
        lines.append(f"\tpartition {part_name} = m")
        lines.append("\t\tmode: import")
        lines.append("\t\tsource =")
        lines.append(tmdl_indent(m_expr, 4))
        lines.append("")
    elif dax_table_expr is not None:
        part_name = quote_tmdl_id(f"{name}-partition")
        lines.append(f"\tpartition {part_name} = calculated")
        lines.append("\t\tmode: import")
        lines.append(f"\t\tsource = {dax_table_expr}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def get_existing_geo_measures() -> List[Dict[str, str]]:
    """All measures referenced by the existing Geographic Analysis & TT_Zone_Hover pages."""
    return [
        {"name": "Total Pickups", "expression": "SUM(gold_geo_zone_activity[pickup_trips])", "formatString": "#,##0", "displayFolder": "01_Core_KPIs"},
        {"name": "Total Dropoffs", "expression": "SUM(gold_geo_zone_activity[dropoff_trips])", "formatString": "#,##0", "displayFolder": "01_Core_KPIs"},
        {"name": "Total Revenue (USD)", "expression": "SUM(gold_geo_zone_activity[sum_revenue_usd])", "formatString": "\\$#,##0.00", "displayFolder": "01_Core_KPIs"},
        {"name": "Avg Fare (USD)", "expression": "DIVIDE(SUM(gold_geo_zone_activity[sum_fare_usd]), SUM(gold_geo_zone_activity[fare_valid_trips]))", "formatString": "\\$#,##0.00", "displayFolder": "01_Core_KPIs"},
        {"name": "Avg Distance (km)", "expression": "DIVIDE(SUM(gold_geo_zone_activity[sum_distance_km]), SUM(gold_geo_zone_activity[distance_valid_trips]))", "formatString": "#,##0.00", "displayFolder": "01_Core_KPIs"},
        {"name": "Avg Duration (min)", "expression": "DIVIDE(SUM(gold_geo_zone_activity[sum_duration_minutes]), [Total Pickups])", "formatString": "#,##0.00", "displayFolder": "01_Core_KPIs"},
        {"name": "Avg Speed (km/h)", "expression": "DIVIDE(SUM(gold_geo_zone_activity[sum_speed_kmh]), SUM(gold_geo_zone_activity[speed_valid_trips]))", "formatString": "#,##0.00", "displayFolder": "01_Core_KPIs"},
        {
            "name": "Pickup Density (Trips per km2)",
            "expression": "VAR _Pickups = [Total Pickups]\nVAR _Area = SUM(dim_taxi_zone[area_km2])\nRETURN\nDIVIDE(_Pickups, _Area)",
            "formatString": "#,##0",
            "displayFolder": "01_Core_KPIs",
        },
        {
            "name": "Selected Zone Title",
            "expression": 'IF(\n\tHASONEVALUE(dim_taxi_zone[zone_name]),\n\tSELECTEDVALUE(dim_taxi_zone[zone_name]) & " (" & SELECTEDVALUE(dim_taxi_zone[borough]) & ")",\n\t"All Selected Zones (Click a zone on the map)"\n)',
            "displayFolder": "01_Core_KPIs",
        },
        {
            "name": "Zone Share of Borough (%)",
            "expression": "VAR _CurrentPickups = [Total Pickups]\nVAR _CurrentBoroughs = VALUES(dim_taxi_zone[borough])\nVAR _BoroughPickups =\n\tCALCULATE(\n\t\t[Total Pickups],\n\t\tREMOVEFILTERS(dim_taxi_zone),\n\t\t_CurrentBoroughs\n\t)\nRETURN\nDIVIDE(_CurrentPickups, _BoroughPickups)",
            "formatString": "0.0%",
            "displayFolder": "01_Core_KPIs",
        },
        {
            "name": "Pickups Prev Month",
            "expression": "IF(\n\tHASONEVALUE(dim_calendar[year_month]),\n\tVAR _CurrentOrder = SELECTEDVALUE(dim_calendar[sort_order])\n\tVAR _PrevOrder =\n\t\tCALCULATE(\n\t\t\tMAX(dim_calendar[sort_order]),\n\t\t\tREMOVEFILTERS(dim_calendar),\n\t\t\tdim_calendar[sort_order] < _CurrentOrder\n\t\t)\n\tRETURN\n\tIF(\n\t\tNOT ISBLANK(_PrevOrder),\n\t\tCALCULATE(\n\t\t\t[Total Pickups],\n\t\t\tREMOVEFILTERS(dim_calendar),\n\t\t\tdim_calendar[sort_order] = _PrevOrder\n\t\t)\n\t)\n)",
            "formatString": "#,##0",
            "displayFolder": "01_Core_KPIs",
        },
        {
            "name": "Pickups MoM (%)",
            "expression": "DIVIDE([Total Pickups] - [Pickups Prev Month], [Pickups Prev Month])",
            "formatString": "+0.0%;-0.0%;0.0%",
            "displayFolder": "01_Core_KPIs",
        },
        {
            "name": "Zone Rank in Borough",
            "expression": "IF(\n\tISINSCOPE(dim_taxi_zone[zone_name]) && NOT ISBLANK([Selected Rank Metric]),\n\tRANKX(ALLSELECTED(dim_taxi_zone[zone_name]), [Selected Rank Metric], , DESC, DENSE)\n)",
            "formatString": "0",
            "displayFolder": "02_Ranking_TopN",
        },
        {
            "name": "Top N Filter Flag",
            "expression": "VAR _TopN = SELECTEDVALUE('Top N Value'[Top N Value], 10)\nVAR _Rank = [Zone Rank in Borough]\nRETURN\nIF(NOT ISBLANK(_Rank) && _Rank <= _TopN, 1, 0)",
            "formatString": "0",
            "displayFolder": "02_Ranking_TopN",
        },
        {
            "name": "Intra-Borough Flow Share (%)",
            "expression": "DIVIDE(\n\tCALCULATE([OD Trips], gold_geo_od_matrix[is_intra_borough] = TRUE()),\n\t[OD Trips]\n)",
            "formatString": "0.0%",
            "displayFolder": "03_OD_Corridors",
        },
        {
            "name": "Net Flow Status",
            "expression": "VAR _Net = [Net Flow]\nRETURN\nSWITCH(\n\tTRUE(),\n\tISBLANK(_Net), BLANK(),\n\t_Net > 500, \"High Deficit (Need Drivers)\",\n\t_Net < -500, \"High Surplus (Excess Empty Cabs)\",\n\t\"Balanced Zone\"\n)",
            "displayFolder": "04_NetFlow_Dispatch",
        },
        {
            "name": "Prescriptive Dispatch Advisory",
            "expression": "VAR _CurrentBoroughs = VALUES(dim_taxi_zone[borough])\nVAR _ZonesInBorough =\n\tFILTER(\n\t\tCALCULATETABLE(\n\t\t\tVALUES(dim_taxi_zone[zone_name]),\n\t\t\tREMOVEFILTERS(dim_taxi_zone),\n\t\t\t_CurrentBoroughs,\n\t\t\tdim_taxi_zone[has_geometry] = TRUE()\n\t\t),\n\t\tNOT ISBLANK([Net Flow])\n\t)\nVAR _DeficitZones = FILTER(_ZonesInBorough, [Net Flow] > 0)\nVAR _SurplusZones = FILTER(_ZonesInBorough, [Net Flow] < 0)\nVAR _TopDeficit = TOPN(1, _DeficitZones, [Net Flow], DESC)\nVAR _TopSurplus = TOPN(1, _SurplusZones, [Net Flow], ASC)\nVAR _DefName = MAXX(_TopDeficit, dim_taxi_zone[zone_name])\nVAR _DefVal = MAXX(_TopDeficit, [Net Flow])\nVAR _SurName = MAXX(_TopSurplus, dim_taxi_zone[zone_name])\nVAR _SurVal = ABS(MAXX(_TopSurplus, [Net Flow]))\nRETURN\nSWITCH(\n\tTRUE(),\n\tNOT ISBLANK(_DefName) && NOT ISBLANK(_SurName),\n\t\t\"DISPATCH ACTION: Reposition idle drivers from [\" & _SurName & \"] (+\" & FORMAT(_SurVal, \"#,##0\") & \" surplus dropoffs) toward [\" & _DefName & \"] (\" & FORMAT(_DefVal, \"#,##0\") & \" unmet pickup deficit).\",\n\tNOT ISBLANK(_DefName),\n\t\t\"ALERT: All zones in this filter show pickup deficit — highest shortage at [\" & _DefName & \"] (\" & FORMAT(_DefVal, \"#,##0\") & \"). Pull cabs from neighboring boroughs.\",\n\tNOT ISBLANK(_SurName),\n\t\t\"SURPLUS: Excess empty vehicles in scope — peak staging surplus at [\" & _SurName & \"] (+\" & FORMAT(_SurVal, \"#,##0\") & \").\",\n\t\"Select a borough or time window to compute dispatch recommendations.\"\n)",
            "displayFolder": "04_NetFlow_Dispatch",
        },
        {
            "name": "CBD Fee Share of Revenue (%)",
            "expression": "DIVIDE([Total CBD Congestion Fee (USD)], [Total Revenue (USD)])",
            "formatString": "0.0%",
            "displayFolder": "05_Congestion_CBD",
        },
        {
            "name": "Congestion Tier",
            "expression": "VAR _Spd = [Avg Speed (km/h)]\nRETURN\nSWITCH(\n\tTRUE(),\n\tISBLANK(_Spd), BLANK(),\n\t_Spd < 15, \"Severe (< 15 km/h)\",\n\t_Spd <= 25, \"Moderate (15-25 km/h)\",\n\t\"Smooth (> 25 km/h)\"\n)",
            "displayFolder": "05_Congestion_CBD",
        },
        {"name": "OD Trips", "expression": "SUM(gold_geo_od_matrix[trip_count])", "formatString": "#,##0", "displayFolder": "03_OD_Corridors"},
        {
            "name": "OD Total Outflow All Destinations",
            "expression": "CALCULATE(\n\t[OD Trips],\n\tREMOVEFILTERS(\n\t\tgold_geo_od_matrix[dropoff_zone_id],\n\t\tgold_geo_od_matrix[dropoff_zone_name],\n\t\tgold_geo_od_matrix[dropoff_borough]\n\t)\n)",
            "formatString": "#,##0",
            "displayFolder": "03_OD_Corridors",
        },
        {"name": "OD Share of Outflow (%)", "expression": "DIVIDE([OD Trips], [OD Total Outflow All Destinations])", "formatString": "0.0%", "displayFolder": "03_OD_Corridors"},
        {"name": "OD Avg Distance (km)", "expression": "DIVIDE(SUM(gold_geo_od_matrix[sum_distance_km]), SUM(gold_geo_od_matrix[distance_valid_trips]))", "formatString": "#,##0.00", "displayFolder": "03_OD_Corridors"},
        {"name": "OD Avg Duration (min)", "expression": "DIVIDE(SUM(gold_geo_od_matrix[sum_duration_minutes]), [OD Trips])", "formatString": "#,##0.00", "displayFolder": "03_OD_Corridors"},
        {"name": "OD Avg Speed (km/h)", "expression": "DIVIDE(SUM(gold_geo_od_matrix[sum_speed_kmh]), SUM(gold_geo_od_matrix[speed_valid_trips]))", "formatString": "#,##0.00", "displayFolder": "03_OD_Corridors"},
        {"name": "OD Avg Fare (USD)", "expression": "DIVIDE(SUM(gold_geo_od_matrix[sum_fare_usd]), SUM(gold_geo_od_matrix[fare_valid_trips]))", "formatString": "\\$#,##0.00", "displayFolder": "03_OD_Corridors"},
        {
            "name": "OD Rank",
            "expression": "IF(\n\tISINSCOPE(gold_geo_od_matrix[dropoff_zone_name]) && NOT ISBLANK([OD Trips]),\n\tRANKX(\n\t\tALLSELECTED(gold_geo_od_matrix[dropoff_zone_name], gold_geo_od_matrix[dropoff_borough]),\n\t\t[OD Trips],\n\t\t,\n\t\tDESC,\n\t\tDENSE\n\t)\n)",
            "formatString": "0",
            "displayFolder": "03_OD_Corridors",
        },
        {"name": "OD Top 10 Flag", "expression": "IF(NOT ISBLANK([OD Rank]) && [OD Rank] <= 10, 1, 0)", "formatString": "0", "displayFolder": "03_OD_Corridors"},
        {"name": "Net Flow", "expression": "[Total Pickups] - [Total Dropoffs]", "formatString": "+#,##0;-#,##0;0", "displayFolder": "04_NetFlow_Dispatch"},
        {"name": "Imbalance Ratio (%)", "expression": "DIVIDE([Net Flow], [Total Pickups] + [Total Dropoffs])", "formatString": "+0.0%;-0.0%;0.0%", "displayFolder": "04_NetFlow_Dispatch"},
        {"name": "Avg App Wait Time (min)", "expression": "DIVIDE(SUM(gold_geo_zone_activity[sum_wait_minutes]), SUM(gold_geo_zone_activity[wait_valid_trips]))", "formatString": "#,##0.00", "displayFolder": "05_Congestion_CBD"},
        {"name": "Total CBD Congestion Fee (USD)", "expression": "SUM(gold_geo_zone_activity[sum_cbd_fee_usd])", "formatString": "\\$#,##0.00", "displayFolder": "05_Congestion_CBD"},
        {"name": "CBD Trip Penetration (%)", "expression": "DIVIDE(SUM(gold_geo_zone_activity[cbd_charged_trips]), [Total Pickups])", "formatString": "0.0%", "displayFolder": "05_Congestion_CBD"},
    ]


def get_q4_forecast_measures() -> List[Dict[str, str]]:
    """Dedicated isolated _Forecast_Measures table so teammate measures remain untouched."""
    return [
        # 01_Q4_Forecast_KPIs
        {"name": "Historical Pickups (Q1-Q3)", "expression": "SUM(gold_q4_zone_forecast[historical_trips])", "formatString": "#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {"name": "Q4 Forecast Pickups (P50)", "expression": "SUM(gold_q4_zone_forecast[forecast_q4_only_p50])", "formatString": "#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {"name": "Q4 Forecast P10 (Lower)", "expression": "SUM(gold_q4_zone_forecast[forecast_q4_only_p10])", "formatString": "#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {"name": "Q4 Forecast P90 (Upper)", "expression": "SUM(gold_q4_zone_forecast[forecast_q4_only_p90])", "formatString": "#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {
            "name": "Q4 Actual Pickups",
            "expression": "CALCULATE(SUM(gold_q4_zone_forecast[actual_trips]), gold_q4_zone_forecast[horizon_type] = \"Q4 Forecast\")",
            "formatString": "#,##0",
            "displayFolder": "01_Q4_Forecast_KPIs",
        },
        {"name": "Chart Forecast Line (P50)", "expression": "SUM(gold_q4_zone_forecast[chart_forecast_p50])", "formatString": "#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {"name": "Chart Forecast Lower (P10)", "expression": "SUM(gold_q4_zone_forecast[chart_forecast_p10])", "formatString": "#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {"name": "Chart Forecast Upper (P90)", "expression": "SUM(gold_q4_zone_forecast[chart_forecast_p90])", "formatString": "#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {"name": "Q4 Naive Baseline Pickups", "expression": "SUM(gold_q4_zone_forecast[baseline_naive_trips])", "formatString": "#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {
            "name": "Q4 Lift vs Q1-Q3 (%)",
            "expression": "VAR _Q4 = [Q4 Forecast Pickups (P50)]\nVAR _Base = SUM(gold_q4_zone_forecast[q1q3_equiv_trips])\nRETURN\nDIVIDE(_Q4 - _Base, _Base)",
            "formatString": "+0.0%;-0.0%;0.0%",
            "displayFolder": "01_Q4_Forecast_KPIs",
        },
        {
            "name": "Forecast Uncertainty Band (%)",
            "expression": "DIVIDE([Q4 Forecast P90 (Upper)] - [Q4 Forecast P10 (Lower)], 2 * [Q4 Forecast Pickups (P50)])",
            "formatString": "0.0%",
            "displayFolder": "01_Q4_Forecast_KPIs",
        },
        {"name": "Q4 Predicted Revenue (USD)", "expression": "SUM(gold_q4_zone_forecast[predicted_revenue_usd])", "formatString": "\\$#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},
        {"name": "Q4 Predicted CBD Fee (USD)", "expression": "SUM(gold_q4_zone_forecast[predicted_cbd_fee_usd])", "formatString": "\\$#,##0", "displayFolder": "01_Q4_Forecast_KPIs"},

        # 02_Validation_MAE
        {
            "name": "Model MAE",
            "expression": "CALCULATE(AVERAGE(gold_q4_model_validation[abs_error]), dim_taxi_zone[has_geometry] = TRUE())",
            "formatString": "#,##0",
            "displayFolder": "02_Validation_MAE",
        },
        {
            "name": "Model WAPE (%)",
            "expression": "CALCULATE(DIVIDE(SUM(gold_q4_model_validation[abs_error]), SUM(gold_q4_model_validation[actual_trips])), dim_taxi_zone[has_geometry] = TRUE())",
            "formatString": "0.00%",
            "displayFolder": "02_Validation_MAE",
        },
        {
            "name": "Model RMSE",
            "expression": "CALCULATE(SQRT(AVERAGE(gold_q4_model_validation[sq_error])), dim_taxi_zone[has_geometry] = TRUE())",
            "formatString": "#,##0",
            "displayFolder": "02_Validation_MAE",
        },
        {
            "name": "Champion Model MAE",
            "expression": "CALCULATE([Model MAE], gold_q4_model_validation[model_name] = \"Hybrid Ensemble (Champion)\")",
            "formatString": "#,##0",
            "displayFolder": "02_Validation_MAE",
        },
        {
            "name": "Baseline Naive MAE",
            "expression": "CALCULATE([Model MAE], gold_q4_model_validation[model_name] = \"Baseline: Last-Month Naive\")",
            "formatString": "#,##0",
            "displayFolder": "02_Validation_MAE",
        },
        {
            "name": "MAE Reduction vs Baseline (%)",
            "expression": "VAR _Base = [Baseline Naive MAE]\nVAR _Champ = [Champion Model MAE]\nRETURN\nDIVIDE(_Base - _Champ, _Base)",
            "formatString": "-0.0%;+0.0%;0.0%",
            "displayFolder": "02_Validation_MAE",
        },
        {
            "name": "P80 Interval Coverage (%)",
            "expression": "CALCULATE(AVERAGE(gold_q4_model_validation[in_p80_band]), gold_q4_model_validation[model_name] = \"Hybrid Ensemble (Champion)\", dim_taxi_zone[has_geometry] = TRUE())",
            "formatString": "0.0%",
            "displayFolder": "02_Validation_MAE",
        },

        # 03_Fleet_Capacity
        {"name": "Q1-Q3 Peak Vehicles Needed", "expression": "SUM(gold_q4_shift_capacity[q1q3_active_vehicles_needed])", "formatString": "#,##0", "displayFolder": "03_Fleet_Capacity"},
        {"name": "Q4 Base Vehicles Needed", "expression": "SUM(gold_q4_shift_capacity[q4_active_vehicles_needed])", "formatString": "#,##0", "displayFolder": "03_Fleet_Capacity"},
        {"name": "Q4 Base Additional Vehicles", "expression": "SUM(gold_q4_shift_capacity[additional_vehicles_needed])", "formatString": "+#,##0;-#,##0;0", "displayFolder": "03_Fleet_Capacity"},
        {
            "name": "Q4 Predicted Wait (min)",
            "expression": "DIVIDE(\n\tSUMX(gold_q4_shift_capacity, gold_q4_shift_capacity[q4_predicted_wait_min] * gold_q4_shift_capacity[q4_forecast_monthly_trips]),\n\tSUM(gold_q4_shift_capacity[q4_forecast_monthly_trips])\n)",
            "formatString": "0.00",
            "displayFolder": "03_Fleet_Capacity",
        },
        {
            "name": "Q4 Predicted Speed (km/h)",
            "expression": "DIVIDE(\n\tSUMX(gold_q4_shift_capacity, gold_q4_shift_capacity[q4_predicted_speed_kmh] * gold_q4_shift_capacity[q4_forecast_monthly_trips]),\n\tSUM(gold_q4_shift_capacity[q4_forecast_monthly_trips])\n)",
            "formatString": "0.00",
            "displayFolder": "03_Fleet_Capacity",
        },

        # 04_Risk_And_WhatIf
        {
            "name": "Scenario Q4 Pickups",
            "expression": "[Q4 Forecast Pickups (P50)] * (1 + [Scenario Shock Value])",
            "formatString": "#,##0",
            "displayFolder": "04_Risk_And_WhatIf",
        },
        {
            "name": "Scenario Q4 Revenue (USD)",
            "expression": "[Q4 Predicted Revenue (USD)] * (1 + [Scenario Shock Value])",
            "formatString": "\\$#,##0",
            "displayFolder": "04_Risk_And_WhatIf",
        },
        {
            "name": "Scenario Q4 CBD Fee (USD)",
            "expression": "[Q4 Predicted CBD Fee (USD)] * (1 + [Scenario Shock Value])",
            "formatString": "\\$#,##0",
            "displayFolder": "04_Risk_And_WhatIf",
        },
        {
            "name": "Q4 Scenario Vehicles Needed",
            "expression": "[Q4 Base Vehicles Needed] * (1 + [Scenario Shock Value])",
            "formatString": "#,##0",
            "displayFolder": "04_Risk_And_WhatIf",
        },
        {
            "name": "Scenario Additional Vehicles",
            "expression": "[Q4 Scenario Vehicles Needed] - [Q1-Q3 Peak Vehicles Needed]",
            "formatString": "+#,##0;-#,##0;0",
            "displayFolder": "04_Risk_And_WhatIf",
        },
        {
            "name": "Q4 Predicted Net Flow",
            "expression": "SUM(gold_q4_zone_risk_action[q4_predicted_net_flow])",
            "formatString": "+#,##0;-#,##0;0",
            "displayFolder": "04_Risk_And_WhatIf",
        },
        {
            "name": "Zone Q4 Stress Score",
            "expression": "AVERAGE(gold_q4_zone_risk_action[q4_stress_score])",
            "formatString": "0.0",
            "displayFolder": "04_Risk_And_WhatIf",
        },
        {
            "name": "Selected Forecast Zone Title",
            "expression": 'IF(\n\tHASONEVALUE(dim_taxi_zone[zone_name]),\n\tSELECTEDVALUE(dim_taxi_zone[zone_name]) & " (" & SELECTEDVALUE(dim_taxi_zone[borough]) & ")  |  Q4 Lift: " & FORMAT([Q4 Lift vs Q1-Q3 (%)], "+0.0%;-0.0%;0.0%"),\n\t"NYC Citywide Q4 Forecast (Click any zone on the map or table to inspect)"\n)',
            "displayFolder": "04_Risk_And_WhatIf",
        },
        {
            "name": "Forecast Action Advisory",
            "expression": 'IF(\n\tHASONEVALUE(dim_taxi_zone[zone_name]),\n\tSELECTEDVALUE(gold_q4_zone_risk_action[recommended_action]) & ": " & SELECTEDVALUE(gold_q4_zone_risk_action[action_rationale]),\n\t"OPS ADVISORY (Shock " & FORMAT([Scenario Shock Value], "+0%;-0%;0%") & "): Reallocate surplus vehicles from contraction zones (Queens/Bronx outer hubs) to Manhattan/Brooklyn Evening Rush surges (" & FORMAT([Scenario Additional Vehicles], "+#,##0;-#,##0;0") & " shift vehicles)."\n)',
            "displayFolder": "04_Risk_And_WhatIf",
        },
    ]


def write_semantic_model() -> None:
    """Creates all TMDL files for NYC_TLC_Dashboard.SemanticModel."""
    if SM_DIR.exists():
        shutil.rmtree(SM_DIR)
    def_dir = SM_DIR / "definition"
    tables_dir = def_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)

    pbism = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2",
        "settings": {},
    }
    (SM_DIR / "definition.pbism").write_text(json.dumps(pbism, indent=2), encoding="utf-8")

    # database.tmdl
    (def_dir / "database.tmdl").write_text(
        "database\n\tcompatibilityLevel: 1600\n",
        encoding="utf-8",
    )

    # expressions.tmdl (centralized pGoldFolderPath pointing to local repo gold/powerbi)
    gold_path_str = str(POWERBI_GOLD_DIR.resolve())
    expr_tmdl = (
        f'expression pGoldFolderPath = "{gold_path_str}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        f"\tlineageTag: {det_uuid('param:pGoldFolderPath')}\n"
    )
    (def_dir / "expressions.tmdl").write_text(expr_tmdl, encoding="utf-8")

    # model.tmdl
    table_names = [
        "dim_calendar",
        "dim_fleet",
        "dim_day_type",
        "dim_time_bucket",
        "dim_taxi_zone",
        "gold_geo_zone_activity",
        "gold_geo_od_matrix",
        "gold_q4_zone_forecast",
        "gold_q4_model_validation",
        "gold_q4_shift_capacity",
        "gold_q4_zone_risk_action",
        "Top N Value",
        "Rank Metric Selector",
        "Scenario Shock %",
        "_Measures",
        "_Forecast_Measures",
    ]
    model_lines = [
        "model Model",
        "\tculture: en-US",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tsourceQueryCulture: en-US",
        "\tdiscourageImplicitMeasures",
        "",
    ]
    for tn in table_names:
        qtn = f"'{tn}'" if any(ch in tn for ch in (" ", "%", "-")) else tn
        model_lines.append(f"ref table {qtn}")
    model_lines.append("")
    model_lines.append("ref cultureInfo en-US")
    (def_dir / "model.tmdl").write_text("\n".join(model_lines) + "\n", encoding="utf-8")

    # cultures/en-US.tmdl
    cultures_dir = def_dir / "cultures"
    cultures_dir.mkdir(parents=True, exist_ok=True)
    (cultures_dir / "en-US.tmdl").write_text("cultureInfo en-US\n", encoding="utf-8")

    # relationships.tmdl (Pure Star Schema, single direction manyToOne)
    rels = [
        ("gold_geo_zone_activity", "year_month", "dim_calendar", "year_month"),
        ("gold_geo_zone_activity", "fleet_type", "dim_fleet", "fleet_type"),
        ("gold_geo_zone_activity", "day_type", "dim_day_type", "day_type"),
        ("gold_geo_zone_activity", "time_bucket", "dim_time_bucket", "time_bucket"),
        ("gold_geo_zone_activity", "zone_id", "dim_taxi_zone", "location_id"),
        ("gold_geo_od_matrix", "year_month", "dim_calendar", "year_month"),
        ("gold_geo_od_matrix", "fleet_type", "dim_fleet", "fleet_type"),
        ("gold_geo_od_matrix", "pickup_zone_id", "dim_taxi_zone", "location_id"),
        ("gold_q4_zone_forecast", "year_month", "dim_calendar", "year_month"),
        ("gold_q4_zone_forecast", "fleet_type", "dim_fleet", "fleet_type"),
        ("gold_q4_zone_forecast", "zone_id", "dim_taxi_zone", "location_id"),
        ("gold_q4_model_validation", "year_month", "dim_calendar", "year_month"),
        ("gold_q4_model_validation", "zone_id", "dim_taxi_zone", "location_id"),
        ("gold_q4_shift_capacity", "zone_id", "dim_taxi_zone", "location_id"),
        ("gold_q4_shift_capacity", "fleet_type", "dim_fleet", "fleet_type"),
        ("gold_q4_shift_capacity", "day_type", "dim_day_type", "day_type"),
        ("gold_q4_shift_capacity", "time_bucket", "dim_time_bucket", "time_bucket"),
        ("gold_q4_zone_risk_action", "zone_id", "dim_taxi_zone", "location_id"),
    ]
    rel_lines: List[str] = []
    for ft, fc, dt, dc in rels:
        rid = det_uuid(f"rel:{ft}.{fc}->{dt}.{dc}")
        rel_lines.append(f"relationship {rid}")
        if ft == "gold_q4_zone_risk_action":
            rel_lines.append("\tfromCardinality: one")
            rel_lines.append("\tcrossFilteringBehavior: bothDirections")
        rel_lines.append(f"\tfromColumn: {quote_tmdl_id(ft)}.{quote_tmdl_id(fc)}")
        rel_lines.append(f"\ttoColumn: {quote_tmdl_id(dt)}.{quote_tmdl_id(dc)}")
        rel_lines.append("")
    (def_dir / "relationships.tmdl").write_text("\n".join(rel_lines), encoding="utf-8")

    # Individual Table TMDL files
    (tables_dir / "dim_calendar.tmdl").write_text(
        build_table_tmdl(
            "dim_calendar",
            columns=[
                {"name": "year_month", "dataType": "string"},
                {"name": "year", "dataType": "int64"},
                {"name": "month_num", "dataType": "int64"},
                {"name": "month_label", "dataType": "string", "sortByColumn": "sort_order"},
                {"name": "quarter", "dataType": "string"},
                {"name": "sort_order", "dataType": "int64"},
            ],
            m_expr=format_m_path_expr("dim_calendar.parquet"),
        ),
        encoding="utf-8",
    )

    (tables_dir / "dim_fleet.tmdl").write_text(
        build_table_tmdl(
            "dim_fleet",
            columns=[
                {"name": "fleet_type", "dataType": "string"},
                {"name": "fleet_label", "dataType": "string", "sortByColumn": "sort_order"},
                {"name": "sort_order", "dataType": "int64"},
            ],
            m_expr=format_m_path_expr("dim_fleet.parquet"),
        ),
        encoding="utf-8",
    )

    (tables_dir / "dim_day_type.tmdl").write_text(
        build_table_tmdl(
            "dim_day_type",
            columns=[
                {"name": "day_type", "dataType": "string", "sortByColumn": "sort_order"},
                {"name": "sort_order", "dataType": "int64"},
            ],
            m_expr=format_m_path_expr("dim_day_type.parquet"),
        ),
        encoding="utf-8",
    )

    (tables_dir / "dim_time_bucket.tmdl").write_text(
        build_table_tmdl(
            "dim_time_bucket",
            columns=[
                {"name": "time_bucket", "dataType": "string", "sortByColumn": "sort_order"},
                {"name": "time_bucket_label", "dataType": "string", "sortByColumn": "sort_order"},
                {"name": "sort_order", "dataType": "int64"},
            ],
            m_expr=format_m_path_expr("dim_time_bucket.parquet"),
        ),
        encoding="utf-8",
    )

    (tables_dir / "dim_taxi_zone.tmdl").write_text(
        build_table_tmdl(
            "dim_taxi_zone",
            columns=[
                {"name": "location_id", "dataType": "int64"},
                {"name": "borough", "dataType": "string"},
                {"name": "zone_name", "dataType": "string"},
                {"name": "service_zone", "dataType": "string"},
                {"name": "centroid_lat", "dataType": "double"},
                {"name": "centroid_lon", "dataType": "double"},
                {"name": "area_km2", "dataType": "double"},
                {"name": "is_airport", "dataType": "boolean"},
                {"name": "has_geometry", "dataType": "boolean"},
                {"name": "wkt", "dataType": "string"},
            ],
            m_expr=format_m_path_expr("dim_taxi_zone.parquet"),
        ),
        encoding="utf-8",
    )

    (tables_dir / "gold_geo_zone_activity.tmdl").write_text(
        build_table_tmdl(
            "gold_geo_zone_activity",
            columns=[
                {"name": "year_month", "dataType": "string"},
                {"name": "fleet_type", "dataType": "string"},
                {"name": "day_type", "dataType": "string"},
                {"name": "time_bucket", "dataType": "string"},
                {"name": "zone_id", "dataType": "int64"},
                {"name": "pickup_trips", "dataType": "int64"},
                {"name": "distance_valid_trips", "dataType": "int64"},
                {"name": "sum_distance_km", "dataType": "double"},
                {"name": "sum_duration_minutes", "dataType": "double"},
                {"name": "speed_valid_trips", "dataType": "int64"},
                {"name": "sum_speed_kmh", "dataType": "double"},
                {"name": "wait_valid_trips", "dataType": "int64"},
                {"name": "sum_wait_minutes", "dataType": "double"},
                {"name": "fare_valid_trips", "dataType": "int64"},
                {"name": "sum_fare_usd", "dataType": "double"},
                {"name": "sum_tip_usd", "dataType": "double"},
                {"name": "sum_cbd_fee_usd", "dataType": "double"},
                {"name": "cbd_charged_trips", "dataType": "int64"},
                {"name": "sum_revenue_usd", "dataType": "double"},
                {"name": "dropoff_trips", "dataType": "int64"},
            ],
            m_expr=format_m_path_expr("gold_geo_zone_activity.parquet"),
        ),
        encoding="utf-8",
    )

    od_m_expr = (
        "let\n"
        "\tFiles = Folder.Contents(pGoldFolderPath),\n"
        '\tMatched = Table.SelectRows(Files, each Text.Lower([Name]) = "gold_geo_od_matrix.parquet"),\n'
        "\tEmptySchema = #table(\n"
        "\t\ttype table [\n"
        "\t\t\tyear_month = text, fleet_type = text,\n"
        "\t\t\tpickup_zone_id = Int64.Type, dropoff_zone_id = Int64.Type, trip_count = Int64.Type,\n"
        "\t\t\tdistance_valid_trips = Int64.Type, sum_distance_km = number, sum_duration_minutes = number,\n"
        "\t\t\tspeed_valid_trips = Int64.Type, sum_speed_kmh = number, fare_valid_trips = Int64.Type,\n"
        "\t\t\tsum_fare_usd = number, sum_revenue_usd = number, pickup_lat = number, pickup_lon = number,\n"
        "\t\t\tdropoff_borough = text, dropoff_zone_name = text, dropoff_lat = number, dropoff_lon = number,\n"
        "\t\t\tis_intra_borough = logical, is_self_loop = logical\n"
        "\t\t],\n"
        "\t\t{}\n"
        "\t),\n"
        "\tSource = if Table.IsEmpty(Matched) then EmptySchema else Parquet.Document(Matched{0}[Content])\n"
        "in\n"
        "\tSource"
    )
    (tables_dir / "gold_geo_od_matrix.tmdl").write_text(
        build_table_tmdl(
            "gold_geo_od_matrix",
            columns=[
                {"name": "year_month", "dataType": "string"},
                {"name": "fleet_type", "dataType": "string"},
                {"name": "pickup_zone_id", "dataType": "int64"},
                {"name": "dropoff_zone_id", "dataType": "int64"},
                {"name": "trip_count", "dataType": "int64"},
                {"name": "distance_valid_trips", "dataType": "int64"},
                {"name": "sum_distance_km", "dataType": "double"},
                {"name": "sum_duration_minutes", "dataType": "double"},
                {"name": "speed_valid_trips", "dataType": "int64"},
                {"name": "sum_speed_kmh", "dataType": "double"},
                {"name": "fare_valid_trips", "dataType": "int64"},
                {"name": "sum_fare_usd", "dataType": "double"},
                {"name": "sum_revenue_usd", "dataType": "double"},
                {"name": "pickup_lat", "dataType": "double"},
                {"name": "pickup_lon", "dataType": "double"},
                {"name": "dropoff_borough", "dataType": "string"},
                {"name": "dropoff_zone_name", "dataType": "string"},
                {"name": "dropoff_lat", "dataType": "double"},
                {"name": "dropoff_lon", "dataType": "double"},
                {"name": "is_intra_borough", "dataType": "boolean"},
                {"name": "is_self_loop", "dataType": "boolean"},
            ],
            m_expr=od_m_expr,
        ),
        encoding="utf-8",
    )

    (tables_dir / "gold_q4_zone_forecast.tmdl").write_text(
        build_table_tmdl(
            "gold_q4_zone_forecast",
            columns=[
                {"name": "year_month", "dataType": "string"},
                {"name": "month_num", "dataType": "int64"},
                {"name": "horizon_type", "dataType": "string"},
                {"name": "zone_id", "dataType": "int64"},
                {"name": "fleet_type", "dataType": "string"},
                {"name": "actual_trips", "dataType": "double"},
                {"name": "historical_trips", "dataType": "double"},
                {"name": "forecast_q4_only_p50", "dataType": "double"},
                {"name": "forecast_q4_only_p10", "dataType": "double"},
                {"name": "forecast_q4_only_p90", "dataType": "double"},
                {"name": "chart_forecast_p50", "dataType": "double"},
                {"name": "chart_forecast_p10", "dataType": "double"},
                {"name": "chart_forecast_p90", "dataType": "double"},
                {"name": "baseline_naive_trips", "dataType": "double"},
                {"name": "baseline_ma3_trips", "dataType": "double"},
                {"name": "q1q3_equiv_trips", "dataType": "double"},
                {"name": "actual_revenue_usd", "dataType": "double"},
                {"name": "predicted_revenue_usd", "dataType": "double"},
                {"name": "actual_cbd_fee_usd", "dataType": "double"},
                {"name": "predicted_cbd_fee_usd", "dataType": "double"},
            ],
            m_expr=format_m_path_expr("gold_q4_zone_forecast.parquet"),
        ),
        encoding="utf-8",
    )

    (tables_dir / "gold_q4_model_validation.tmdl").write_text(
        build_table_tmdl(
            "gold_q4_model_validation",
            columns=[
                {"name": "eval_split", "dataType": "string"},
                {"name": "model_name", "dataType": "string", "sortByColumn": "model_order"},
                {"name": "model_order", "dataType": "int64"},
                {"name": "is_baseline", "dataType": "boolean"},
                {"name": "year_month", "dataType": "string"},
                {"name": "zone_id", "dataType": "int64"},
                {"name": "actual_trips", "dataType": "double"},
                {"name": "predicted_trips", "dataType": "double"},
                {"name": "abs_error", "dataType": "double"},
                {"name": "sq_error", "dataType": "double"},
                {"name": "signed_error", "dataType": "double"},
                {"name": "in_p80_band", "dataType": "int64"},
            ],
            m_expr=format_m_path_expr("gold_q4_model_validation.parquet"),
        ),
        encoding="utf-8",
    )

    (tables_dir / "gold_q4_shift_capacity.tmdl").write_text(
        build_table_tmdl(
            "gold_q4_shift_capacity",
            columns=[
                {"name": "zone_id", "dataType": "int64"},
                {"name": "fleet_type", "dataType": "string"},
                {"name": "day_type", "dataType": "string"},
                {"name": "time_bucket", "dataType": "string"},
                {"name": "q1q3_monthly_trips", "dataType": "double"},
                {"name": "q4_forecast_monthly_trips", "dataType": "double"},
                {"name": "q4_actual_monthly_trips", "dataType": "double"},
                {"name": "q4_shift_lift_pct", "dataType": "double"},
                {"name": "forecast_daily_trips", "dataType": "double"},
                {"name": "forecast_hourly_trips", "dataType": "double"},
                {"name": "avg_trip_cycle_min", "dataType": "double"},
                {"name": "q1q3_active_vehicles_needed", "dataType": "double"},
                {"name": "q4_active_vehicles_needed", "dataType": "double"},
                {"name": "additional_vehicles_needed", "dataType": "double"},
                {"name": "q4_predicted_wait_min", "dataType": "double"},
                {"name": "q4_predicted_speed_kmh", "dataType": "double"},
            ],
            m_expr=format_m_path_expr("gold_q4_shift_capacity.parquet"),
        ),
        encoding="utf-8",
    )

    (tables_dir / "gold_q4_zone_risk_action.tmdl").write_text(
        build_table_tmdl(
            "gold_q4_zone_risk_action",
            columns=[
                {"name": "zone_id", "dataType": "int64"},
                {"name": "q1q3_avg_monthly_trips", "dataType": "double"},
                {"name": "q4_forecast_total_trips", "dataType": "double"},
                {"name": "q4_actual_total_trips", "dataType": "double"},
                {"name": "q4_forecast_p10_total", "dataType": "double"},
                {"name": "q4_forecast_p90_total", "dataType": "double"},
                {"name": "q4_lift_pct", "dataType": "double"},
                {"name": "uncertainty_band_pct", "dataType": "double"},
                {"name": "q4_predicted_net_flow", "dataType": "double"},
                {"name": "q4_predicted_avg_speed_kmh", "dataType": "double"},
                {"name": "q4_predicted_avg_wait_min", "dataType": "double"},
                {"name": "q4_predicted_revenue_usd", "dataType": "double"},
                {"name": "q4_predicted_cbd_fee_usd", "dataType": "double"},
                {"name": "q4_peak_vehicles_needed", "dataType": "double"},
                {"name": "q4_peak_vehicles_delta", "dataType": "double"},
                {"name": "q4_stress_score", "dataType": "double"},
                {"name": "action_priority_rank", "dataType": "int64"},
                {"name": "recommended_action", "dataType": "string"},
                {"name": "action_rationale", "dataType": "string"},
            ],
            m_expr=format_m_path_expr("gold_q4_zone_risk_action.parquet"),
        ),
        encoding="utf-8",
    )

    # Calculated Parameter Tables
    (tables_dir / "Top N Value.tmdl").write_text(
        build_table_tmdl(
            "Top N Value",
            columns=[{"name": "Top N Value", "dataType": "int64", "sourceColumn": "[Value]"}],
            dax_table_expr="GENERATESERIES(5, 25, 5)",
            measures=[{"name": "Top N Value Value", "expression": "SELECTEDVALUE('Top N Value'[Top N Value], 10)", "formatString": "0"}],
        ),
        encoding="utf-8",
    )

    (tables_dir / "Rank Metric Selector.tmdl").write_text(
        build_table_tmdl(
            "Rank Metric Selector",
            columns=[
                {"name": "Metric Name", "dataType": "string", "sourceColumn": "[Metric Name]", "sortByColumn": "Sort Order"},
                {"name": "Sort Order", "dataType": "int64", "sourceColumn": "[Sort Order]"},
            ],
            dax_table_expr='DATATABLE("Metric Name", STRING, "Sort Order", INTEGER, {{"Pickups", 1}, {"Revenue", 2}, {"Avg Speed", 3}, {"Density per km2", 4}})',
            measures=[
                {
                    "name": "Selected Rank Metric",
                    "expression": 'VAR _Choice = SELECTEDVALUE(\'Rank Metric Selector\'[Metric Name], "Pickups")\nRETURN\nSWITCH(\n\t_Choice,\n\t"Revenue", [Total Revenue (USD)],\n\t"Avg Speed", [Avg Speed (km/h)],\n\t"Density per km2", [Pickup Density (Trips per km2)],\n\t[Total Pickups]\n)',
                    "formatString": "#,##0",
                }
            ],
        ),
        encoding="utf-8",
    )

    (tables_dir / "Scenario Shock %.tmdl").write_text(
        build_table_tmdl(
            "Scenario Shock %",
            columns=[{"name": "Scenario Shock %", "dataType": "double", "formatString": "+0%;-0%;0%", "sourceColumn": "[Value]"}],
            dax_table_expr="GENERATESERIES(-0.15, 0.25, 0.05)",
            measures=[
                {
                    "name": "Scenario Shock Value",
                    "expression": "SELECTEDVALUE('Scenario Shock %'[Scenario Shock %], 0)",
                    "formatString": "+0%;-0%;0%",
                }
            ],
        ),
        encoding="utf-8",
    )

    # Measure-only tables (_Measures and _Forecast_Measures)
    (tables_dir / "_Measures.tmdl").write_text(
        build_table_tmdl(
            "_Measures",
            columns=[{"name": "Placeholder", "dataType": "int64", "sourceColumn": "[Value]", "isHidden": True}],
            dax_table_expr="SELECTCOLUMNS({1}, \"Value\", [Value])",
            measures=get_existing_geo_measures(),
        ),
        encoding="utf-8",
    )

    (tables_dir / "_Forecast_Measures.tmdl").write_text(
        build_table_tmdl(
            "_Forecast_Measures",
            columns=[{"name": "Placeholder", "dataType": "int64", "sourceColumn": "[Value]", "isHidden": True}],
            dax_table_expr="SELECTCOLUMNS({1}, \"Value\", [Value])",
            measures=get_q4_forecast_measures(),
        ),
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# PBIR Visual Helpers (matching Power BI visualContainer/2.15.0)
# ---------------------------------------------------------------------------

SCHEMA_VC = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.15.0/schema.json"
SCHEMA_PAGE = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"


def col_ref(entity: str, prop: str) -> Dict[str, Any]:
    return {
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": f"{entity}.{prop}",
        "nativeQueryRef": prop,
    }


def meas_ref(entity: str, prop: str, display_name: str | None = None) -> Dict[str, Any]:
    obj: Dict[str, Any] = {
        "field": {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": f"{entity}.{prop}",
        "nativeQueryRef": display_name or prop,
    }
    if display_name:
        obj["displayName"] = display_name
    return obj


def lit(val: str) -> Dict[str, Any]:
    return {"expr": {"Literal": {"Value": val}}}


def make_has_geometry_filter(filter_name: str = "geom_filter") -> Dict[str, Any]:
    return {
        "name": filter_name,
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": "dim_taxi_zone"}}, "Property": "has_geometry"}},
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "d", "Entity": "dim_taxi_zone", "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "has_geometry"}}],
                            "Values": [[{"Literal": {"Value": "true"}}]],
                        }
                    }
                }
            ],
        },
        "howCreated": "User",
    }


def make_q4_quarter_filter(filter_name: str = "q4_quarter_filter") -> Dict[str, Any]:
    return {
        "name": filter_name,
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": "dim_calendar"}}, "Property": "quarter"}},
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "c", "Entity": "dim_calendar", "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}}, "Property": "quarter"}}],
                            "Values": [[{"Literal": {"Value": "'Q4 2025'"}}]],
                        }
                    }
                }
            ],
        },
        "howCreated": "User",
    }


def make_holdout_split_filter(filter_name: str = "holdout_split_filter") -> Dict[str, Any]:
    return {
        "name": filter_name,
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": "gold_q4_model_validation"}}, "Property": "eval_split"}},
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "v", "Entity": "gold_q4_model_validation", "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "v"}}, "Property": "eval_split"}}],
                            "Values": [[{"Literal": {"Value": "'Out-of-Sample Holdout (Q4 Oct-Dec)'"}}]],
                        }
                    }
                }
            ],
        },
        "howCreated": "User",
    }


def make_textbox(vid: str, x: float, y: float, w: float, h: float, z: int, text: str, font_pt: str = "16pt") -> Dict[str, Any]:
    return {
        "$schema": SCHEMA_VC,
        "name": vid,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "textbox",
            "objects": {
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
            },
            "drillFilterOtherVisuals": True,
        },
    }


def make_slicer(
    vid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    entity: str,
    prop: str,
    title: str,
    default_value_literal: str | None = None,
    filters: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    proj = col_ref(entity, prop)
    proj["active"] = True
    general_props: Dict[str, Any] = {"orientation": lit("1D")}
    if default_value_literal is not None:
        general_props["filter"] = {
            "filter": {
                "Version": 2,
                "From": [{"Name": "t", "Entity": entity, "Type": 0}],
                "Where": [
                    {
                        "Condition": {
                            "In": {
                                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}}],
                                "Values": [[lit(default_value_literal)["expr"]]],
                            }
                        }
                    }
                ],
            }
        }
    vis: Dict[str, Any] = {
        "$schema": SCHEMA_VC,
        "name": vid,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [proj]}}},
            "objects": {
                "data": [{"properties": {"mode": lit("'Dropdown'")}}],
                "general": [{"properties": general_props}],
                "dropdown": [{"properties": {"accentBarShow": lit("false"), "borderRadius": lit("10L")}}],
            },
            "visualContainerObjects": {
                "title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontSize": lit("10D")}}],
                "padding": [{"properties": {"top": lit("4D"), "bottom": lit("2D"), "left": lit("6D"), "right": lit("6D")}}],
            },
            "drillFilterOtherVisuals": True,
        },
    }
    if filters:
        vis["filterConfig"] = {"filters": filters}
    return vis


def make_card_visual(
    vid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    measures_list: List[Tuple[str, str]],
    rows: int = 1,
    cols: int = 5,
    font_size: str = "15D",
    show_label: bool = True,
) -> Dict[str, Any]:
    projections = [meas_ref(ent, m) for ent, m in measures_list]
    objects: Dict[str, Any] = {
        "layout": [{"properties": {"style": lit("'Table'"), "orientation": lit("0D"), "rowCount": lit(f"{rows}L"), "columnCount": lit(f"{cols}L")}}],
        "value": [{"properties": {"fontSize": lit(font_size), "bold": lit("true"), "textWrap": lit("true")}, "selector": {"id": "default"}}],
    }
    if not show_label:
        objects["label"] = [{"properties": {"show": lit("false")}, "selector": {"id": "default"}}]
    return {
        "$schema": SCHEMA_VC,
        "name": vid,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "cardVisual",
            "query": {"queryState": {"Data": {"projections": projections}}},
            "objects": objects,
            "drillFilterOtherVisuals": True,
        },
    }


def make_shape_map(
    vid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    value_entity: str,
    value_measure: str,
    title: str,
    tooltip_page_id: str,
) -> Dict[str, Any]:
    return {
        "$schema": SCHEMA_VC,
        "name": vid,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "shapeMap",
            "query": {
                "queryState": {
                    "Category": {"projections": [col_ref("dim_taxi_zone", "location_id")]},
                    "Value": {"projections": [meas_ref(value_entity, value_measure)]},
                }
            },
            "objects": {
                "shape": [
                    {
                        "properties": {
                            "datasourceType": lit("'file_upload'"),
                            "map": {
                                "geoJson": {
                                    "type": lit("'packaged'"),
                                    "name": lit("'nyc_taxi_zones.topojson'"),
                                    "content": {
                                        "expr": {
                                            "ResourcePackageItem": {
                                                "PackageName": "RegisteredResources",
                                                "PackageType": 1,
                                                "ItemName": "nyc_taxi_zones4259516681459834.topojson",
                                            }
                                        }
                                    },
                                }
                            },
                            "projectionEnum": lit("'albersUsa'"),
                        }
                    }
                ],
                "dataPoint": [
                    {
                        "properties": {
                            "fillRule": {
                                "linearGradient3": {
                                    "min": {"color": lit("'#0284C7'")},
                                    "mid": {"color": lit("'#E2E8F0'")},
                                    "max": {"color": lit("'#DC2626'")},
                                    "nullColoringStrategy": {"strategy": lit("'asZero'")},
                                }
                            }
                        }
                    }
                ],
                "zoom": [{"properties": {"autoZoom": lit("false"), "selectionZoom": lit("false"), "manualZoom": lit("false")}}],
            },
            "visualContainerObjects": {
                "visualTooltip": [{"properties": {"section": lit(f"'{tooltip_page_id}'")}}],
                "title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontSize": lit("12D")}}],
            },
            "drillFilterOtherVisuals": True,
        },
        "filterConfig": {"filters": [make_has_geometry_filter(f"geom_{vid[:6]}")]},
    }


def make_line_chart(
    vid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    cat_entity: str,
    cat_prop: str,
    y_measures: List[Tuple[str, str]],
    title: str,
) -> Dict[str, Any]:
    cat = col_ref(cat_entity, cat_prop)
    cat["active"] = True
    return {
        "$schema": SCHEMA_VC,
        "name": vid,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "lineChart",
            "query": {
                "queryState": {
                    "Category": {"projections": [cat]},
                    "Y": {"projections": [meas_ref(e, m) for e, m in y_measures]},
                },
                "sortDefinition": {"sort": [{"field": col_ref(cat_entity, cat_prop)["field"], "direction": "Ascending"}]},
            },
            "objects": {
                "legend": [{"properties": {"show": lit("true"), "position": lit("'Top'")}}],
                "categoryAxis": [{"properties": {"show": lit("true"), "showAxisTitle": lit("false")}}],
                "valueAxis": [{"properties": {"show": lit("true"), "roundRange": lit("true")}}],
            },
            "visualContainerObjects": {
                "title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontSize": lit("12D")}}],
                "subTitle": [{"properties": {"show": lit("false")}}],
            },
            "drillFilterOtherVisuals": True,
        },
    }


def make_bar_or_col_chart(
    vid: str,
    visual_type: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    cat_entity: str,
    cat_prop: str,
    y_measures: List[Tuple[str, str]],
    title: str,
    tooltip_measures: List[Tuple[str, str]] | None = None,
    filters: List[Dict[str, Any]] | None = None,
    sort_by_measure: Tuple[str, str, str] | None = None,
) -> Dict[str, Any]:
    cat = col_ref(cat_entity, cat_prop)
    cat["active"] = True
    qs: Dict[str, Any] = {
        "Category": {"projections": [cat]},
        "Y": {"projections": [meas_ref(e, m) for e, m in y_measures]},
    }
    if tooltip_measures:
        qs["Tooltips"] = {"projections": [meas_ref(e, m) for e, m in tooltip_measures]}

    query: Dict[str, Any] = {"queryState": qs}
    if sort_by_measure:
        se, sm, sdir = sort_by_measure
        query["sortDefinition"] = {"sort": [{"field": meas_ref(se, sm)["field"], "direction": sdir}]}

    vis: Dict[str, Any] = {
        "$schema": SCHEMA_VC,
        "name": vid,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": visual_type,
            "query": query,
            "objects": {
                "legend": [{"properties": {"show": lit("true" if len(y_measures) > 1 else "false"), "position": lit("'Top'")}}],
                "categoryAxis": [{"properties": {"show": lit("true"), "showAxisTitle": lit("false"), "fontSize": lit("10D")}}],
                "valueAxis": [{"properties": {"show": lit("true"), "roundRange": lit("true")}}],
                "labels": [{"properties": {"show": lit("true")}}],
            },
            "visualContainerObjects": {
                "title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontSize": lit("12D")}}],
                "subTitle": [{"properties": {"show": lit("false")}}],
            },
            "drillFilterOtherVisuals": True,
        },
    }
    if filters:
        vis["filterConfig"] = {"filters": filters}
    return vis


def make_scatter_chart(
    vid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    detail_entity: str,
    detail_prop: str,
    legend_entity: str,
    legend_prop: str,
    x_meas: Tuple[str, str],
    y_meas: Tuple[str, str],
    size_meas: Tuple[str, str],
    title: str,
    filters: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    det = col_ref(detail_entity, detail_prop)
    det["active"] = True
    leg = col_ref(legend_entity, legend_prop)
    leg["active"] = True
    vis: Dict[str, Any] = {
        "$schema": SCHEMA_VC,
        "name": vid,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "scatterChart",
            "query": {
                "queryState": {
                    "Details": {"projections": [det]},
                    "Series": {"projections": [leg]},
                    "X": {"projections": [meas_ref(*x_meas)]},
                    "Y": {"projections": [meas_ref(*y_meas)]},
                    "Size": {"projections": [meas_ref(*size_meas)]},
                }
            },
            "objects": {
                "legend": [{"properties": {"show": lit("true"), "position": lit("'Top'")}}],
                "categoryAxis": [{"properties": {"show": lit("true")}}],
                "valueAxis": [{"properties": {"show": lit("true")}}],
            },
            "visualContainerObjects": {
                "title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontSize": lit("12D")}}],
                "subTitle": [{"properties": {"show": lit("false")}}],
            },
            "drillFilterOtherVisuals": True,
        },
    }
    if filters:
        vis["filterConfig"] = {"filters": filters}
    return vis


def make_table_ex(
    vid: str,
    x: float,
    y: float,
    w: float,
    h: float,
    z: int,
    items: List[Tuple[str, str, str, str]],
    title: str,
    sort_meas: Tuple[str, str] | None = None,
    filters: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    projections = []
    for kind, ent, prop, disp in items:
        if kind == "Col":
            p = col_ref(ent, prop)
            p["displayName"] = disp
            projections.append(p)
        else:
            projections.append(meas_ref(ent, prop, disp))

    query: Dict[str, Any] = {"queryState": {"Values": {"projections": projections}}}
    if sort_meas:
        query["sortDefinition"] = {"sort": [{"field": meas_ref(*sort_meas)["field"], "direction": "Descending"}]}

    vis: Dict[str, Any] = {
        "$schema": SCHEMA_VC,
        "name": vid,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "tableEx",
            "query": query,
            "visualContainerObjects": {
                "title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontSize": lit("12D")}}],
                "subTitle": [{"properties": {"show": lit("false")}}],
            },
            "drillFilterOtherVisuals": True,
        },
    }
    if filters:
        vis["filterConfig"] = {"filters": filters}
    return vis


def write_page(page_id: str, page_json: Dict[str, Any], visuals: List[Dict[str, Any]]) -> None:
    pdir = REPORT_DIR / "definition" / "pages" / page_id
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "page.json").write_text(json.dumps(page_json, indent=2), encoding="utf-8")
    for v in visuals:
        vdir = pdir / "visuals" / v["name"]
        vdir.mkdir(parents=True, exist_ok=True)
        (vdir / "visual.json").write_text(json.dumps(v, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Report Generator (Preserves Teammate Pages + Adds Q4 Tabs)
# ---------------------------------------------------------------------------

def write_report() -> None:
    if REPORT_DIR.exists():
        shutil.rmtree(REPORT_DIR)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    # Extract existing Report/* files verbatim from backup PBIX
    with zipfile.ZipFile(BACKUP_PBIX_PATH) as z:
        for member in z.namelist():
            if member.startswith("Report/"):
                rel = member[len("Report/"):]
                if not rel or rel.endswith("/"):
                    continue
                target = REPORT_DIR / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(member))

    # Write definition.pbir linking Report -> SemanticModel
    pbir = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{PROJECT_NAME}.SemanticModel"}},
    }
    (REPORT_DIR / "definition.pbir").write_text(json.dumps(pbir, indent=2), encoding="utf-8")

    PAGE_GEO = "0661a8670ecae4109a6d"
    PAGE_TT_GEO = "5db031ced19ee5f2e397"
    PAGE_Q4_FC = "q4forecastmain000001"
    PAGE_Q4_OPS = "q4fleetopsrisk000002"
    PAGE_TT_Q4 = "ttq4forecast00000003"

    # Update pages.json: keep Geographic Analysis intact, add 2 new Q4 tabs + tooltip
    pages_meta = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [PAGE_GEO, PAGE_Q4_FC, PAGE_Q4_OPS, PAGE_TT_GEO, PAGE_TT_Q4],
        "activePageName": PAGE_Q4_FC,
    }
    (REPORT_DIR / "definition" / "pages" / "pages.json").write_text(json.dumps(pages_meta, indent=2), encoding="utf-8")

    # 1) Tooltip Pages: hide TT_Zone_Hover & TT_Forecast_Zone from the tab bar
    tt_geo_path = REPORT_DIR / "definition" / "pages" / PAGE_TT_GEO / "page.json"
    tt_geo_json = json.loads(tt_geo_path.read_text(encoding="utf-8"))
    tt_geo_json["visibility"] = "HiddenInViewMode"
    tt_geo_path.write_text(json.dumps(tt_geo_json, indent=2), encoding="utf-8")

    # Tooltip Page: TT_Forecast_Zone
    write_page(
        PAGE_TT_Q4,
        {
            "$schema": SCHEMA_PAGE,
            "name": PAGE_TT_Q4,
            "displayName": "TT_Forecast_Zone",
            "displayOption": "FitToPage",
            "height": 260,
            "width": 340,
            "type": "Tooltip",
            "visibility": "HiddenInViewMode",
        },
        [
            make_card_visual(
                "q4tt0000000000000001", 0, 0, 340, 86, 1000,
                [("_Forecast_Measures", "Selected Forecast Zone Title")],
                rows=1, cols=1, font_size="12D", show_label=False,
            ),
            make_card_visual(
                "q4tt0000000000000002", 0, 88, 340, 172, 2000,
                [
                    ("_Forecast_Measures", "Q4 Forecast Pickups (P50)"),
                    ("_Forecast_Measures", "Q4 Lift vs Q1-Q3 (%)"),
                    ("_Forecast_Measures", "Q4 Predicted Revenue (USD)"),
                    ("_Forecast_Measures", "Zone Q4 Stress Score"),
                ],
                rows=2, cols=2, font_size="13D", show_label=True,
            ),
        ],
    )

    # 2) Tab: Q4 Demand Forecast (Main Forecasting + Validation Page)
    fc_visuals = [
        make_textbox(
            "q4fc0000000000000001", 16, 10, 740, 56, 1000,
            "NYC TLC MOBILITY | Q4 DEMAND FORECAST & VALIDATION", "16pt",
        ),
        make_slicer("q4fc0000000000000002", 772, 8, 250, 62, 2000, "dim_taxi_zone", "borough", "Borough", filters=[make_has_geometry_filter("f_boro_fc")]),
        make_slicer("q4fc0000000000000003", 1032, 8, 280, 62, 3000, "dim_taxi_zone", "zone_name", "Taxi Zone", filters=[make_has_geometry_filter("f_zone_fc")]),
        make_slicer("q4fc0000000000000004", 1322, 8, 280, 62, 4000, "dim_fleet", "fleet_label", "Fleet"),
        make_slicer("q4fc0000000000000005", 1612, 8, 292, 62, 5000, "gold_q4_model_validation", "eval_split", "Validation Split", default_value_literal="'Out-of-Sample Holdout (Q4 Oct-Dec)'"),
        make_card_visual(
            "q4fc0000000000000006", 16, 80, 1180, 104, 6000,
            [
                ("_Forecast_Measures", "Q4 Forecast Pickups (P50)"),
                ("_Forecast_Measures", "Q4 Lift vs Q1-Q3 (%)"),
                ("_Forecast_Measures", "Forecast Uncertainty Band (%)"),
                ("_Forecast_Measures", "Champion Model MAE"),
                ("_Forecast_Measures", "MAE Reduction vs Baseline (%)"),
            ],
            rows=1, cols=5, font_size="16D", show_label=True,
        ),
        make_card_visual(
            "q4fc0000000000000007", 1210, 80, 694, 104, 7000,
            [("_Forecast_Measures", "Selected Forecast Zone Title")],
            rows=1, cols=1, font_size="13D", show_label=False,
        ),
        make_shape_map(
            "q4fc0000000000000008", 16, 196, 740, 868, 8000,
            "_Forecast_Measures", "Q4 Lift vs Q1-Q3 (%)",
            "Projected Q4 Surge vs Q1-Q3 Baseline (%) by Zone", PAGE_TT_Q4,
        ),
        make_line_chart(
            "q4fc0000000000000009", 772, 196, 1132, 424, 9000,
            "dim_calendar", "month_label",
            [
                ("_Forecast_Measures", "Historical Pickups (Q1-Q3)"),
                ("_Forecast_Measures", "Chart Forecast Line (P50)"),
                ("_Forecast_Measures", "Chart Forecast Lower (P10)"),
                ("_Forecast_Measures", "Chart Forecast Upper (P90)"),
                ("_Forecast_Measures", "Q4 Actual Pickups"),
            ],
            "2025 Monthly Demand Trajectory: Historical Actuals vs Q4 Forecast (P10/P50/P90) & Blind Actuals",
        ),
        make_bar_or_col_chart(
            "q4fc0000000000000010", "clusteredBarChart", 772, 634, 560, 430, 10000,
            "gold_q4_model_validation", "model_name",
            [("_Forecast_Measures", "Model MAE")],
            "Model Validation Benchmark: Mean Absolute Error (MAE, Lower is Better)",
            tooltip_measures=[("_Forecast_Measures", "Model WAPE (%)"), ("_Forecast_Measures", "Model RMSE")],
            sort_by_measure=("_Forecast_Measures", "Model MAE", "Ascending"),
        ),
        make_bar_or_col_chart(
            "q4fc0000000000000011", "clusteredColumnChart", 1348, 634, 556, 430, 11000,
            "dim_calendar", "month_label",
            [
                ("_Forecast_Measures", "Q4 Forecast Pickups (P50)"),
                ("_Forecast_Measures", "Q4 Actual Pickups"),
                ("_Forecast_Measures", "Q4 Naive Baseline Pickups"),
            ],
            "Q4 Monthly Accuracy: Champion Forecast vs Actuals & Naive Baseline",
            filters=[make_q4_quarter_filter("f_q4_col")],
        ),
    ]
    write_page(
        PAGE_Q4_FC,
        {
            "$schema": SCHEMA_PAGE,
            "name": PAGE_Q4_FC,
            "displayName": "Q4 Demand Forecast",
            "displayOption": "FitToPage",
            "height": 1080,
            "width": 1920,
            "pageBinding": {"name": det_uuid("pb:q4fc"), "type": "Default", "parameters": []},
        },
        fc_visuals,
    )

    # 3) Tab: Q4 Fleet & Risk Ops (Real-World Shift Capacity, Risk Matrix, Action Playbook & What-If)
    ops_visuals = [
        make_textbox(
            "q4op0000000000000001", 16, 10, 620, 56, 1000,
            "NYC TLC MOBILITY | Q4 FLEET CAPACITY, RISK & WHAT-IF", "15pt",
        ),
        make_slicer("q4op0000000000000002", 648, 8, 196, 62, 2000, "dim_taxi_zone", "borough", "Borough", filters=[make_has_geometry_filter("f_boro_op")]),
        make_slicer("q4op0000000000000003", 854, 8, 230, 62, 3000, "dim_fleet", "fleet_label", "Fleet"),
        make_slicer("q4op0000000000000004", 1094, 8, 160, 62, 4000, "dim_day_type", "day_type", "Day Type"),
        make_slicer("q4op0000000000000005", 1264, 8, 210, 62, 5000, "dim_time_bucket", "time_bucket_label", "Time Bucket"),
        make_slicer("q4op0000000000000006", 1484, 8, 240, 62, 6000, "gold_q4_zone_risk_action", "recommended_action", "Action Tier"),
        make_slicer("q4op0000000000000007", 1734, 8, 170, 62, 7000, "Scenario Shock %", "Scenario Shock %", "Demand Shock %", default_value_literal="'0%'"),
        make_card_visual(
            "q4op0000000000000008", 16, 80, 1140, 104, 8000,
            [
                ("_Forecast_Measures", "Scenario Q4 Pickups"),
                ("_Forecast_Measures", "Scenario Q4 Revenue (USD)"),
                ("_Forecast_Measures", "Scenario Q4 CBD Fee (USD)"),
                ("_Forecast_Measures", "Q4 Scenario Vehicles Needed"),
                ("_Forecast_Measures", "Scenario Additional Vehicles"),
            ],
            rows=1, cols=5, font_size="15D", show_label=True,
        ),
        make_card_visual(
            "q4op0000000000000009", 1170, 80, 734, 104, 9000,
            [("_Forecast_Measures", "Forecast Action Advisory")],
            rows=1, cols=1, font_size="12D", show_label=False,
        ),
        make_bar_or_col_chart(
            "q4op0000000000000010", "clusteredColumnChart", 16, 196, 936, 424, 10000,
            "dim_time_bucket", "time_bucket_label",
            [
                ("_Forecast_Measures", "Q1-Q3 Peak Vehicles Needed"),
                ("_Forecast_Measures", "Q4 Scenario Vehicles Needed"),
            ],
            "Little's Law Active Vehicles Needed by Shift Window (Q1-Q3 Baseline vs Q4 Scenario)",
            tooltip_measures=[("_Forecast_Measures", "Scenario Additional Vehicles"), ("_Forecast_Measures", "Q4 Predicted Wait (min)")],
        ),
        make_scatter_chart(
            "q4op0000000000000011", 968, 196, 936, 424, 11000,
            "dim_taxi_zone", "zone_name",
            "gold_q4_zone_risk_action", "recommended_action",
            ("_Forecast_Measures", "Q4 Lift vs Q1-Q3 (%)"),
            ("_Forecast_Measures", "Q4 Predicted Wait (min)"),
            ("_Forecast_Measures", "Q4 Forecast Pickups (P50)"),
            "Q4 Early-Warning Risk Quadrant: Seasonal Demand Lift (%) vs Predicted App Wait Time (min)",
            filters=[make_has_geometry_filter("f_scat_geom")],
        ),
        make_table_ex(
            "q4op0000000000000012", 16, 634, 1180, 430, 12000,
            [
                ("Col", "dim_taxi_zone", "zone_name", "Taxi Zone"),
                ("Col", "dim_taxi_zone", "borough", "Borough"),
                ("Meas", "_Forecast_Measures", "Q4 Forecast Pickups (P50)", "Q4 Trips (P50)"),
                ("Meas", "_Forecast_Measures", "Q4 Lift vs Q1-Q3 (%)", "Q4 Lift %"),
                ("Meas", "_Forecast_Measures", "Q4 Predicted Net Flow", "Pred Net Flow"),
                ("Meas", "_Forecast_Measures", "Scenario Additional Vehicles", "Delta Vehicles"),
                ("Meas", "_Forecast_Measures", "Zone Q4 Stress Score", "Stress (0-100)"),
                ("Col", "gold_q4_zone_risk_action", "recommended_action", "Action Playbook"),
            ],
            "Prescriptive Q4 Zone Action Playbook (Ranked by Composite Stress Score)",
            sort_meas=("_Forecast_Measures", "Zone Q4 Stress Score"),
            filters=[make_has_geometry_filter("f_tbl_geom")],
        ),
        make_bar_or_col_chart(
            "q4op0000000000000013", "clusteredBarChart", 1212, 634, 692, 430, 13000,
            "dim_taxi_zone", "zone_name",
            [("_Forecast_Measures", "Scenario Additional Vehicles")],
            "Driver Reallocation Arbitrage: Additional Shift Vehicles Needed by Zone",
            tooltip_measures=[("_Forecast_Measures", "Q4 Lift vs Q1-Q3 (%)"), ("_Forecast_Measures", "Zone Q4 Stress Score")],
            filters=[make_has_geometry_filter("f_bar_geom")],
            sort_by_measure=("_Forecast_Measures", "Scenario Additional Vehicles", "Descending"),
        ),
    ]
    write_page(
        PAGE_Q4_OPS,
        {
            "$schema": SCHEMA_PAGE,
            "name": PAGE_Q4_OPS,
            "displayName": "Q4 Fleet & Risk Ops",
            "displayOption": "FitToPage",
            "height": 1080,
            "width": 1920,
            "pageBinding": {"name": det_uuid("pb:q4ops"), "type": "Default", "parameters": []},
        },
        ops_visuals,
    )

    # Remove Scenario Shock default filter if Power BI slicer prefers clean unselected numeric range; wait:
    # For numeric GENERATESERIES slicer, default_value_literal "'0%'" would pass a string literal to a double column!
    # Fix: pass 0D (double literal) for numeric column!
    slicer_path = REPORT_DIR / "definition" / "pages" / PAGE_Q4_OPS / "visuals" / "q4op0000000000000007" / "visual.json"
    sdata = json.loads(slicer_path.read_text(encoding="utf-8"))
    del sdata["visual"]["objects"]["general"][0]["properties"]["filter"]
    slicer_path.write_text(json.dumps(sdata, indent=2), encoding="utf-8")


def write_pbip_root() -> None:
    FORECAST_DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    pbip = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": f"{PROJECT_NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True},
    }
    PBIP_PATH.write_text(json.dumps(pbip, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Verification Suite
# ---------------------------------------------------------------------------

def verify_project() -> None:
    errors: List[str] = []

    # 1. Verify JSON validity of all .pbip, .pbism, .pbir, and Report/*.json files
    for p in [PBIP_PATH, SM_DIR / "definition.pbism", REPORT_DIR / "definition.pbir"]:
        if not p.exists():
            errors.append(f"Missing required project file: {p}")
        else:
            json.loads(p.read_text(encoding="utf-8"))

    for jf in REPORT_DIR.rglob("*.json"):
        try:
            json.loads(jf.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Invalid JSON in {jf}: {exc}")

    # 2. Parse TMDL tables, columns, measures, and verify tab indentation
    defined_cols: Set[Tuple[str, str]] = set()
    defined_measures: Set[Tuple[str, str]] = set()
    defined_tables: Set[str] = set()

    for tmdl in (SM_DIR / "definition").rglob("*.tmdl"):
        text = tmdl.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), 1):
            if line.startswith(" "):
                errors.append(f"Space indentation found in {tmdl.name}:{idx}: {line[:40]!r}")

        if tmdl.parent.name == "tables":
            lines = text.splitlines()
            tname = lines[0].replace("table ", "", 1).strip().strip("'")
            defined_tables.add(tname)
            for line in lines[1:]:
                stripped = line.lstrip("\t")
                indent_level = len(line) - len(stripped)
                if indent_level == 1 and stripped.startswith("column "):
                    cname = stripped[len("column "):].split("=")[0].strip().strip("'")
                    defined_cols.add((tname, cname))
                elif indent_level == 1 and stripped.startswith("measure "):
                    mname = stripped[len("measure "):].split("=")[0].strip().strip("'")
                    defined_measures.add((tname, mname))

    # 3. Verify all relationships point to defined tables and columns
    rel_text = (SM_DIR / "definition" / "relationships.tmdl").read_text(encoding="utf-8")
    for line in rel_text.splitlines():
        s = line.strip()
        if s.startswith("fromColumn:") or s.startswith("toColumn:"):
            ref = s.split(":", 1)[1].strip()
            t, c = ref.split(".", 1)
            t = t.strip("'")
            c = c.strip("'")
            if (t, c) not in defined_cols:
                errors.append(f"Relationship references missing column: {t}.{c}")

    # 4. Walk every visual across ALL report pages and check every Column & Measure reference
    refs: Set[Tuple[str, str, str, str]] = set()

    def walk_refs(obj: Any, page_name: str) -> None:
        if isinstance(obj, dict):
            if "Column" in obj:
                e = obj["Column"].get("Expression", {}).get("SourceRef", {}).get("Entity")
                p = obj["Column"].get("Property")
                if e and p:
                    refs.add(("Col", e, p, page_name))
            if "Measure" in obj:
                e = obj["Measure"].get("Expression", {}).get("SourceRef", {}).get("Entity")
                p = obj["Measure"].get("Property")
                if e and p:
                    refs.add(("Measure", e, p, page_name))
            for v in obj.values():
                walk_refs(v, page_name)
        elif isinstance(obj, list):
            for v in obj:
                walk_refs(v, page_name)

    pages_dir = REPORT_DIR / "definition" / "pages"
    pages_meta = json.loads((pages_dir / "pages.json").read_text(encoding="utf-8"))
    for pid in pages_meta["pageOrder"]:
        pjson = json.loads((pages_dir / pid / "page.json").read_text(encoding="utf-8"))
        pname = pjson["displayName"]
        for vf in (pages_dir / pid / "visuals").rglob("visual.json"):
            walk_refs(json.loads(vf.read_text(encoding="utf-8")), pname)

    for kind, ent, prop, pname in sorted(refs):
        if kind == "Col" and (ent, prop) not in defined_cols:
            errors.append(f"Page '{pname}' references missing Column: {ent}.{prop}")
        elif kind == "Measure" and (ent, prop) not in defined_measures:
            errors.append(f"Page '{pname}' references missing Measure: {ent}.{prop}")

    print("\n" + "=" * 78)
    print("           POWER BI PROJECT (.PBIP / TMDL / PBIR) VERIFICATION           ")
    print("=" * 78)
    print(f"  Project Path      : {PBIP_PATH}")
    print(f"  Report Pages      : {len(pages_meta['pageOrder'])} ({', '.join(json.loads((pages_dir / p / 'page.json').read_text(encoding='utf-8'))['displayName'] for p in pages_meta['pageOrder'])})")
    print(f"  TMDL Tables       : {len(defined_tables)}")
    print(f"  TMDL Columns      : {len(defined_cols)}")
    print(f"  TMDL Measures     : {len(defined_measures)}")
    print(f"  Visual Field Refs : {len(refs)} checked across all pages")
    print(f"  Errors Found      : {len(errors)}")
    print("=" * 78 + "\n")

    if errors:
        for e in errors:
            print("  ERROR:", e)
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate and verify NYC_TLC_Dashboard.pbip with Q4 Forecast tabs")
    parser.add_argument("--verify", action="store_true", help="Run structural and semantic verification after build")
    args = parser.parse_args()

    write_pbip_root()
    write_semantic_model()
    write_report()
    print(f"Generated Power BI Project at: {PBIP_PATH}")

    if args.verify:
        verify_project()


if __name__ == "__main__":
    main()
