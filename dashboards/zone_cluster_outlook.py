"""Zone Cluster Outlook — Interactive BI Dashboard (DuckDB + Streamlit + Plotly).

Serves pre-computed Gold clustering Parquet marts from `data/gold/clustering/` using
in-process DuckDB SQL queries and renders an executive stacked layout:
- Top Filter Bar: Borough, Time, Metrics, and Algorithm Toggle (K-Means vs DBSCAN)
- 3 Centered KPI Cards: Chosen Clusters (K), Silhouette Score, Within-Cluster SSE
- Card 1: Spatial Segmentation (Choropleth Map) with floating top-right legend
- Card 2: Behavioral Profiles (Feature Centroids) with vertical dotted gridlines & Z-score tooltips
- Card 3: Prescriptive Fleet Operations styled table with colored cluster indicators
- Collapsible Expander: Elbow Curve (K=2..8), 24-Hour Cluster Rhythm & CSV Zone Explorer
"""

import html
import json
from pathlib import Path
from typing import Dict, List, Tuple

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLUSTER_GOLD_DIR = PROJECT_ROOT / "data" / "gold" / "clustering"
GEOJSON_PATH = PROJECT_ROOT / "data" / "gold" / "powerbi" / "nyc_taxi_zones.geojson"

FEATURE_META: List[Tuple[str, str, str]] = [
    ("avg_daily_pickups", "Daily Trips", ",.1f"),
    ("pickup_dropoff_ratio", "PU/DO Ratio", ".2f"),
    ("avg_trip_distance", "Avg Distance (mi)", ".2f"),
    ("avg_tip_pct", "Avg Tip (%)", ".1f"),
    ("weekday_rush_share", "Weekday Rush (%)", ".1f"),
    ("late_night_weekend_share", "Weekend Night (%)", ".1f"),
]

METRIC_OPTIONS: Dict[str, str] = {
    "Cluster Assignment": "cluster_legend",
    "Avg Daily Pickups": "avg_daily_pickups",
    "Pickup/Dropoff Ratio": "pickup_dropoff_ratio",
    "Avg Trip Distance (mi)": "avg_trip_distance",
    "Avg Tip %": "avg_tip_pct",
    "Weekday Rush Share %": "weekday_rush_share",
    "Late Night Weekend Share %": "late_night_weekend_share",
}

CLUSTER_COLORS: Dict[str, str] = {
    "C0": "#4361EE",  # Indigo Blue — Transit Hubs
    "C1": "#F97316",  # Warm Orange — Midtown Core
    "C2": "#9333EA",  # Purple — Late Night
    "C3": "#22C55E",  # Emerald Green — Outer Suburbs
    "-1": "#64748B",  # Slate Gray — DBSCAN Noise / Outliers
    "D0": "#4361EE",
    "D1": "#22C55E",
    "D2": "#F97316",
    "D3": "#9333EA",
    "D4": "#06B6D4",
    "D5": "#EC4899",
}

BOROUGH_VIEWPORTS: Dict[str, Tuple[float, float, float]] = {
    "All Boroughs": (40.7128, -73.9400, 9.8),
    "Manhattan": (40.7750, -73.9650, 11.2),
    "Brooklyn": (40.6500, -73.9500, 10.9),
    "Queens": (40.7150, -73.8300, 10.6),
    "Bronx": (40.8500, -73.8650, 11.3),
    "Staten Island": (40.5800, -74.1500, 11.0),
    "EWR": (40.6895, -74.1745, 12.2),
}


@st.cache_resource
def get_duckdb_conn() -> duckdb.DuckDBPyConnection:
    """Returns a cached in-process DuckDB connection."""
    return duckdb.connect(database=":memory:")


@st.cache_data(show_spinner=False)
def load_geojson() -> Dict:
    """Loads simplified WGS84 NYC Taxi Zones GeoJSON."""
    with open(GEOJSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@st.cache_data(show_spinner=False)
def get_filter_options() -> Tuple[List[str], List[str]]:
    """Queries available time periods and boroughs from Gold clustering Parquets via DuckDB."""
    con = get_duckdb_conn()
    kpis_file = str(CLUSTER_GOLD_DIR / "gold_cluster_kpis.parquet").replace("\\", "/")
    assign_file = str(CLUSTER_GOLD_DIR / "gold_cluster_zone_assignments.parquet").replace("\\", "/")

    periods_df = con.execute(
        f"""
        SELECT DISTINCT time_period,
            CASE
                WHEN period_type = 'full_year' THEN 0
                WHEN period_type = 'quarter' THEN 1
                ELSE 2
            END AS p_rank
        FROM read_parquet('{kpis_file}')
        ORDER BY p_rank, time_period
        """
    ).df()

    boroughs_df = con.execute(
        f"""
        SELECT DISTINCT borough
        FROM read_parquet('{assign_file}')
        WHERE borough IS NOT NULL AND borough != 'Unknown'
        ORDER BY borough
        """
    ).df()

    return periods_df["time_period"].tolist(), ["All Boroughs"] + boroughs_df["borough"].tolist()


@st.cache_data(show_spinner=False)
def query_dashboard_data(time_period: str, algorithm: str, borough: str) -> Dict[str, pd.DataFrame]:
    """Queries KPIs, zone assignments, centroids, elbow curve, and hourly profiles via DuckDB."""
    con = get_duckdb_conn()
    assign_path = str(CLUSTER_GOLD_DIR / "gold_cluster_zone_assignments.parquet").replace("\\", "/")
    cent_path = str(CLUSTER_GOLD_DIR / "gold_cluster_centroids.parquet").replace("\\", "/")
    kpi_path = str(CLUSTER_GOLD_DIR / "gold_cluster_kpis.parquet").replace("\\", "/")
    elbow_path = str(CLUSTER_GOLD_DIR / "gold_cluster_elbow.parquet").replace("\\", "/")
    hourly_path = str(CLUSTER_GOLD_DIR / "gold_cluster_hourly_profile.parquet").replace("\\", "/")

    kpi_df = con.execute(
        f"""
        SELECT *
        FROM read_parquet('{kpi_path}')
        WHERE time_period = ? AND algorithm = ?
        """,
        [time_period, algorithm],
    ).df()

    if borough == "All Boroughs":
        zones_df = con.execute(
            f"""
            SELECT *,
                   cluster_id || ': ' || zone_group AS cluster_legend
            FROM read_parquet('{assign_path}')
            WHERE time_period = ? AND algorithm = ?
            ORDER BY total_pickups DESC
            """,
            [time_period, algorithm],
        ).df()
    else:
        zones_df = con.execute(
            f"""
            SELECT *,
                   cluster_id || ': ' || zone_group AS cluster_legend
            FROM read_parquet('{assign_path}')
            WHERE time_period = ? AND algorithm = ? AND borough = ?
            ORDER BY total_pickups DESC
            """,
            [time_period, algorithm, borough],
        ).df()

    centroids_df = con.execute(
        f"""
        SELECT *,
               cluster_id || ': ' || zone_group AS cluster_legend
        FROM read_parquet('{cent_path}')
        WHERE time_period = ? AND algorithm = ?
        ORDER BY CASE WHEN cluster_id = '-1' THEN 'ZZ' ELSE cluster_id END
        """,
        [time_period, algorithm],
    ).df()

    elbow_df = con.execute(
        f"""
        SELECT *
        FROM read_parquet('{elbow_path}')
        WHERE time_period = ?
        ORDER BY k
        """,
        [time_period],
    ).df()

    hourly_df = pd.DataFrame()
    if Path(hourly_path).exists():
        hourly_df = con.execute(
            f"""
            SELECT *,
                   cluster_id || ': ' || zone_group AS cluster_legend
            FROM read_parquet('{hourly_path}')
            WHERE time_period = ? AND algorithm = ?
            ORDER BY cluster_id, hour_of_day
            """,
            [time_period, algorithm],
        ).df()

    return {
        "kpi": kpi_df,
        "zones": zones_df,
        "centroids": centroids_df,
        "elbow": elbow_df,
        "hourly": hourly_df,
    }


def inject_custom_css() -> None:
    """Applies clean cool-gray canvas, white elevated cards, centered KPIs, and ops table styling."""
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #F4F6FA;
        }
        .block-container {
            padding-top: 1.15rem;
            padding-bottom: 2rem;
            max-width: 1440px;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 1.05rem 1.25rem;
            text-align: center;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.06);
        }
        .kpi-title {
            font-size: 0.85rem;
            font-weight: 800;
            letter-spacing: 0.04em;
            color: #0F172A;
            text-transform: uppercase;
            margin-bottom: 0.25rem;
        }
        .kpi-value {
            font-size: 2.05rem;
            font-weight: 800;
            color: #0F172A;
            line-height: 1.15;
            margin-bottom: 0.2rem;
        }
        .kpi-sub {
            font-size: 0.86rem;
            font-weight: 500;
            color: #475569;
        }
        .section-card-header {
            font-size: 0.98rem;
            font-weight: 800;
            letter-spacing: 0.02em;
            color: #0F172A;
            text-transform: uppercase;
            margin-bottom: 0.45rem;
            display: flex;
            align-items: center;
            gap: 0.4rem;
        }
        .info-icon {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 17px;
            height: 17px;
            border-radius: 50%;
            border: 1.5px solid #94A3B8;
            color: #64748B;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: none;
            cursor: help;
        }
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0 !important;
            border-radius: 10px !important;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.06);
            padding: 0.85rem 1.15rem 0.95rem 1.15rem !important;
        }
        .ops-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.9rem;
            color: #1E293B;
        }
        .ops-table thead th {
            background-color: #F1F5F9;
            color: #0F172A;
            font-weight: 700;
            text-align: left;
            padding: 0.65rem 0.85rem;
            border-bottom: 1.5px solid #CBD5E1;
        }
        .ops-table tbody td {
            padding: 0.68rem 0.85rem;
            border-bottom: 1px solid #E2E8F0;
            vertical-align: middle;
        }
        .ops-table tbody tr:last-child td {
            border-bottom: none;
        }
        .ops-table tbody tr:hover {
            background-color: #F8FAFC;
        }
        .cluster-dot {
            display: inline-block;
            width: 11px;
            height: 11px;
            border-radius: 50%;
            margin-right: 0.5rem;
            vertical-align: middle;
        }
        .zone-meta {
            display: block;
            font-size: 0.76rem;
            color: #64748B;
            margin-top: 0.1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def silhouette_rating(score: float) -> str:
    """Returns concise qualitative rating matching mockup parenthetical subtitle."""
    if score >= 0.50:
        return "Strong"
    if score >= 0.35:
        return "Reasonable"
    if score >= 0.25:
        return "Moderate"
    return "Overlapping"


def build_choropleth_map(
    zones_df: pd.DataFrame,
    geojson: Dict,
    metric_label: str,
    borough: str,
) -> go.Figure:
    """Builds full-width street-backed NYC Taxi Zone choropleth with floating top-right legend."""
    metric_col = METRIC_OPTIONS[metric_label]
    lat, lon, zoom = BOROUGH_VIEWPORTS.get(borough, BOROUGH_VIEWPORTS["All Boroughs"])

    plot_df = zones_df.copy()
    plot_df["cluster_order"] = plot_df["cluster_id"].apply(lambda c: "ZZ" if c == "-1" else c)
    plot_df = plot_df.sort_values("cluster_order")

    custom_cols = [
        "zone_name",
        "borough",
        "cluster_legend",
        "avg_daily_pickups",
        "pickup_dropoff_ratio",
        "avg_trip_distance",
        "avg_tip_pct",
        "weekday_rush_share",
        "late_night_weekend_share",
    ]

    if metric_col == "cluster_legend":
        color_discrete_map = {}
        for _, row in plot_df[["cluster_id", "cluster_legend"]].drop_duplicates().iterrows():
            color_discrete_map[row["cluster_legend"]] = CLUSTER_COLORS.get(row["cluster_id"], "#64748B")

        fig = px.choropleth_map(
            plot_df,
            geojson=geojson,
            locations="location_id",
            featureidkey="properties.LocationID",
            color="cluster_legend",
            color_discrete_map=color_discrete_map,
            custom_data=custom_cols,
            map_style="carto-positron",
            center={"lat": lat, "lon": lon},
            zoom=zoom,
            opacity=0.76,
        )
        fig.update_layout(
            legend=dict(
                title_text="",
                x=0.985,
                y=0.96,
                xanchor="right",
                yanchor="top",
                bgcolor="rgba(255, 255, 255, 0.94)",
                bordercolor="#CBD5E1",
                borderwidth=1,
                font=dict(size=13, color="#0F172A"),
                itemsizing="constant",
            )
        )
    else:
        fig = px.choropleth_map(
            plot_df,
            geojson=geojson,
            locations="location_id",
            featureidkey="properties.LocationID",
            color=metric_col,
            color_continuous_scale="YlOrRd",
            custom_data=custom_cols,
            map_style="carto-positron",
            center={"lat": lat, "lon": lon},
            zoom=zoom,
            opacity=0.78,
            labels={metric_col: metric_label},
        )
        fig.update_layout(
            coloraxis_colorbar=dict(
                title=dict(text=metric_label, font=dict(size=12)),
                bgcolor="rgba(255, 255, 255, 0.92)",
                x=0.985,
                xanchor="right",
            )
        )

    hover_tpl = (
        "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
        "Cluster: <b>%{customdata[2]}</b><br>"
        "────────────────────────<br>"
        "Daily Trips: %{customdata[3]:,.1f}<br>"
        "PU/DO Ratio: %{customdata[4]:.2f}<br>"
        "Avg Distance: %{customdata[5]:.2f} mi<br>"
        "Avg Tip %: %{customdata[6]:.1f}%<br>"
        "Weekday Rush %: %{customdata[7]:.1f}%<br>"
        "Weekend Night %: %{customdata[8]:.1f}%<extra></extra>"
    )
    fig.update_traces(hovertemplate=hover_tpl, marker_line_width=0.6, marker_line_color="#334155")
    fig.update_layout(margin=dict(l=0, r=0, t=4, b=0), height=540)
    return fig


def build_centroid_line_chart(centroids_df: pd.DataFrame, zones_df: pd.DataFrame, borough: str) -> go.Figure:
    """Plots normalized Z-score centroids with vertical dotted gridlines and Low/Mid/High ticks."""
    feat_keys = [f[0] for f in FEATURE_META]
    feat_names = [f[1] for f in FEATURE_META]

    fig = go.Figure()
    all_z_vals: List[float] = []

    if borough != "All Boroughs" and not zones_df.empty:
        grouped = zones_df.groupby(["cluster_id", "cluster_legend"], as_index=False)
        for (cid, clegend), sub in grouped:
            z_vals = [float(sub[f"z_{k}"].mean()) for k in feat_keys]
            raw_vals = [float(sub[k].mean()) for k in feat_keys]
            all_z_vals.extend(z_vals)
            color = CLUSTER_COLORS.get(cid, "#64748B")
            fig.add_trace(
                go.Scatter(
                    x=feat_names,
                    y=z_vals,
                    mode="lines+markers",
                    name=clegend,
                    line=dict(color=color, width=2.8, dash="dot" if cid == "-1" else "solid"),
                    marker=dict(size=10, color=color),
                    customdata=raw_vals,
                    hovertemplate=(
                        f"<b>{clegend}</b> ({len(sub)} zones)<br>"
                        "Feature: %{x}<br>"
                        "Z-Score: %{y:+.2f}σ<br>"
                        "Borough Mean: %{customdata:,.2f}<extra></extra>"
                    ),
                )
            )
    else:
        for _, row in centroids_df.iterrows():
            cid = row["cluster_id"]
            clegend = row["cluster_legend"]
            z_vals = [float(row[f"z_{k}"]) for k in feat_keys]
            raw_vals = [float(row[f"raw_{k}"]) for k in feat_keys]
            all_z_vals.extend(z_vals)
            color = CLUSTER_COLORS.get(cid, "#64748B")
            fig.add_trace(
                go.Scatter(
                    x=feat_names,
                    y=z_vals,
                    mode="lines+markers",
                    name=clegend,
                    line=dict(color=color, width=2.8, dash="dot" if cid == "-1" else "solid"),
                    marker=dict(size=10, color=color),
                    customdata=raw_vals,
                    hovertemplate=(
                        f"<b>{clegend}</b> ({int(row['zone_count'])} zones)<br>"
                        "Feature: %{x}<br>"
                        "Z-Score: %{y:+.2f}σ<br>"
                        "Raw Mean: %{customdata:,.2f}<extra></extra>"
                    ),
                )
            )

    y_min = min(all_z_vals) if all_z_vals else -1.5
    y_max = max(all_z_vals) if all_z_vals else 1.5
    low_tick = round(min(y_min, -0.8), 2)
    high_tick = round(max(y_max, 0.8), 2)
    pad = max((high_tick - low_tick) * 0.14, 0.25)

    fig.update_layout(
        yaxis=dict(
            title=dict(text="Normalized Z-score", font=dict(size=13, color="#334155")),
            tickvals=[low_tick, 0.0, high_tick],
            ticktext=["Low", "Mid", "High"],
            range=[low_tick - pad, high_tick + pad],
            showgrid=False,
            showline=True,
            linecolor="#94A3B8",
            zeroline=False,
            tickfont=dict(size=12, color="#334155"),
        ),
        xaxis=dict(
            showgrid=True,
            gridcolor="#CBD5E1",
            griddash="dot",
            gridwidth=1.2,
            showline=True,
            linecolor="#94A3B8",
            tickfont=dict(size=12, color="#1E293B"),
        ),
        height=355,
        margin=dict(l=20, r=20, t=42, b=16),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.03,
            x=0.0,
            font=dict(size=13, color="#0F172A"),
            itemsizing="constant",
        ),
        hovermode="x unified",
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
    )
    return fig


def build_parallel_coordinates(zones_df: pd.DataFrame) -> go.Figure:
    """Plots zone-level Z-score parallel coordinates color-coded by cluster."""
    df = zones_df.copy()
    unique_cids = sorted(df["cluster_id"].unique(), key=lambda c: "ZZ" if c == "-1" else c)
    cid_to_idx = {c: i for i, c in enumerate(unique_cids)}
    df["cluster_num"] = df["cluster_id"].map(cid_to_idx)

    n = max(len(unique_cids) - 1, 1)
    colorscale = [[i / n if len(unique_cids) > 1 else 0.0, CLUSTER_COLORS.get(c, "#64748B")] for i, c in enumerate(unique_cids)]
    if len(unique_cids) == 1:
        colorscale = [[0.0, CLUSTER_COLORS.get(unique_cids[0], "#64748B")], [1.0, CLUSTER_COLORS.get(unique_cids[0], "#64748B")]]

    dimensions = [
        dict(
            label=label,
            values=df[f"z_{key}"].round(2),
            range=[min(-2.0, float(df[f"z_{key}"].min())), max(3.0, float(df[f"z_{key}"].max()))],
        )
        for key, label, _ in FEATURE_META
    ]

    fig = go.Figure(
        data=go.Parcoords(
            line=dict(
                color=df["cluster_num"],
                colorscale=colorscale,
                showscale=True,
                colorbar=dict(
                    title="Cluster",
                    tickvals=list(range(len(unique_cids))),
                    ticktext=unique_cids,
                ),
            ),
            dimensions=dimensions,
        )
    )
    fig.update_layout(height=355, margin=dict(l=40, r=30, t=35, b=16), paper_bgcolor="#FFFFFF")
    return fig


def build_operations_table(centroids_df: pd.DataFrame, zones_df: pd.DataFrame, borough: str) -> pd.DataFrame:
    """Prepares Prescriptive Fleet Operations rows synced to Algorithm & Borough filter."""
    if borough == "All Boroughs":
        ops = centroids_df.copy()
    else:
        counts = zones_df.groupby("cluster_id", as_index=False).agg(
            zone_count=("location_id", "count"),
            total_pickups=("total_pickups", "sum"),
        )
        boro_total = max(float(counts["total_pickups"].sum()), 1.0)
        counts["pickup_share_pct"] = (counts["total_pickups"] / boro_total * 100.0).round(2)
        ops = centroids_df.drop(columns=["zone_count", "total_pickups", "pickup_share_pct"]).merge(
            counts, on="cluster_id", how="inner"
        )
    return ops.copy()


def render_operations_html(ops_df: pd.DataFrame) -> str:
    """Renders the 5-column Prescriptive Fleet Operations HTML table with colored cluster dots."""
    rows_html: List[str] = []
    for _, r in ops_df.iterrows():
        cid = str(r["cluster_id"])
        display_num = cid[1:] if cid.startswith(("C", "D")) and len(cid) > 1 else cid
        color = CLUSTER_COLORS.get(cid, "#64748B")
        z_group = html.escape(str(r["zone_group"]))
        z_count = int(r["zone_count"])
        share = float(r["pickup_share_pct"])
        chars = html.escape(str(r["key_characteristics"]))
        peak = html.escape(str(r["peak_window"]))
        strategy = html.escape(str(r["dispatch_strategy"]))

        rows_html.append(
            f"<tr>"
            f"<td style='white-space:nowrap;font-weight:700;'>"
            f"<span class='cluster-dot' style='background:{color};'></span>{html.escape(display_num)}</td>"
            f"<td style='font-weight:600;'>{z_group}"
            f"<span class='zone-meta'>{z_count} zones · {share:.1f}% pickups</span></td>"
            f"<td>{chars}</td>"
            f"<td style='white-space:nowrap;'>{peak}</td>"
            f"<td>{strategy}</td>"
            f"</tr>"
        )

    return (
        "<table class='ops-table'>"
        "<thead><tr>"
        "<th style='width:10%;'>Cluster ID</th>"
        "<th style='width:18%;'>Zone Group</th>"
        "<th style='width:27%;'>Key Characteristics</th>"
        "<th style='width:17%;'>Peak Window</th>"
        "<th style='width:28%;'>Dispatch Strategy</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
    )


def build_elbow_chart(elbow_df: pd.DataFrame) -> go.Figure:
    """Dual-axis validation plot showing K-Means Inertia (SSE) and Silhouette Score for K=2..8."""
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(
            x=elbow_df["k"],
            y=elbow_df["inertia"],
            name="Within-Cluster SSE (Inertia)",
            mode="lines+markers",
            line=dict(color="#4361EE", width=3),
            marker=dict(size=8),
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=elbow_df["k"],
            y=elbow_df["silhouette_score"],
            name="Silhouette Score",
            mode="lines+markers",
            line=dict(color="#F97316", width=3, dash="dash"),
            marker=dict(size=8),
        ),
        secondary_y=True,
    )
    fig.add_vline(x=4, line_dash="dot", line_color="#9333EA", annotation_text="Selected K=4")
    fig.update_layout(
        title="K-Means Elbow & Silhouette Validation (K=2..8)",
        xaxis=dict(title="Number of Clusters (K)", dtick=1),
        height=340,
        margin=dict(l=10, r=10, t=45, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
    )
    fig.update_yaxes(title_text="SSE (Inertia)", secondary_y=False)
    fig.update_yaxes(title_text="Silhouette Score", secondary_y=True)
    return fig


def build_hourly_chart(hourly_df: pd.DataFrame) -> go.Figure:
    """Plots 24-hour pickup distribution (% of cluster daily trips) per cluster."""
    fig = go.Figure()
    for (cid, clegend), sub in hourly_df.groupby(["cluster_id", "cluster_legend"]):
        sub_sorted = sub.sort_values("hour_of_day")
        fig.add_trace(
            go.Scatter(
                x=sub_sorted["hour_of_day"],
                y=sub_sorted["hourly_share_pct"],
                mode="lines+markers",
                name=clegend,
                line=dict(color=CLUSTER_COLORS.get(cid, "#64748B"), width=2.5),
                marker=dict(size=5),
            )
        )
    fig.update_layout(
        title="24-Hour Pickup Rhythm by Cluster (% of Cluster Volume)",
        xaxis=dict(title="Hour of Day (0–23)", dtick=2),
        yaxis_title="Share of Daily Pickups (%)",
        height=340,
        margin=dict(l=10, r=10, t=45, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        hovermode="x unified",
    )
    return fig


def main() -> None:
    st.set_page_config(
        page_title="Zone Cluster Outlook — NYC TLC",
        page_icon="🗺️",
        layout="wide",
    )
    inject_custom_css()

    if not (CLUSTER_GOLD_DIR / "gold_cluster_kpis.parquet").exists():
        st.error(
            "Clustering Gold Marts not found at `data/gold/clustering/`. "
            "Run `python -m src.cluster.spark_cluster_marts --year 2025` and `python -m src.cluster.cluster_model` first."
        )
        st.stop()

    periods, boroughs = get_filter_options()
    geojson = load_geojson()

    # --------------------------------------------------------------------------
    # Top Filter Bar (matches mockup single horizontal row)
    # --------------------------------------------------------------------------
    f_col1, f_col2, f_col3, f_col4 = st.columns([1.05, 1.1, 1.25, 1.15], gap="medium")
    with f_col1:
        selected_borough = st.selectbox("Borough:", boroughs, index=0)
    with f_col2:
        default_p_idx = periods.index("Full Year 2025") if "Full Year 2025" in periods else 0
        selected_period = st.selectbox("Time:", periods, index=default_p_idx)
    with f_col3:
        selected_metric = st.selectbox("Metrics:", list(METRIC_OPTIONS.keys()), index=0)
    with f_col4:
        selected_algo = st.radio("Algorithm:", ["K-Means", "DBSCAN"], horizontal=True)

    data = query_dashboard_data(selected_period, selected_algo, selected_borough)
    kpi = data["kpi"].iloc[0]
    zones_df = data["zones"]
    centroids_df = data["centroids"]
    elbow_df = data["elbow"]
    hourly_df = data["hourly"]

    # --------------------------------------------------------------------------
    # KPI Summary Row (3 Centered Elevated Cards)
    # --------------------------------------------------------------------------
    k1, k2, k3 = st.columns(3, gap="medium")
    chosen_k = int(kpi["chosen_k"])
    noise_zones = int(kpi["noise_zones"])
    sil_score = float(kpi["silhouette_score"])
    sse_val = float(kpi["within_cluster_sse"])

    with k1:
        if selected_algo == "K-Means":
            k_val_html = f"{chosen_k}"
            k_sub = "(Optimal Elbow)"
        else:
            eps_val = float(kpi["dbscan_eps"]) if pd.notna(kpi["dbscan_eps"]) else 0.0
            k_val_html = f"{chosen_k} <span style='font-size:1.15rem;color:#64748B;'>(+{noise_zones} Noise)</span>"
            k_sub = f"(Density · eps={eps_val:.2f})"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-title">Chosen Clusters (K):</div>
                <div class="kpi-value">{k_val_html}</div>
                <div class="kpi-sub">{k_sub}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with k2:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-title">Silhouette Score:</div>
                <div class="kpi-value">{sil_score:.2f}</div>
                <div class="kpi-sub">({silhouette_rating(sil_score)})</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with k3:
        sse_sub = "(Convergence)" if selected_algo == "K-Means" else "(Non-Noise Inertia)"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-title">Within-Cluster SSE:</div>
                <div class="kpi-value">{sse_val:,.2f}</div>
                <div class="kpi-sub">{sse_sub}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")

    # --------------------------------------------------------------------------
    # Card 1: Full-Width Spatial Segmentation (Choropleth Map)
    # --------------------------------------------------------------------------
    with st.container(border=True):
        st.markdown(
            "<div class='section-card-header'>SPATIAL SEGMENTATION (Choropleth Map)</div>",
            unsafe_allow_html=True,
        )
        map_fig = build_choropleth_map(zones_df, geojson, selected_metric, selected_borough)
        st.plotly_chart(map_fig, width="stretch")

    # --------------------------------------------------------------------------
    # Card 2: Full-Width Behavioral Profiles (Feature Centroids)
    # --------------------------------------------------------------------------
    with st.container(border=True):
        tooltip_note = (
            "Each line plots a cluster's Z-score standardized centroid (mean = 0, std = 1) "
            "across the 6 behavioral features so volumes and percentage shares compare on equal footing."
        )
        st.markdown(
            f"<div class='section-card-header'>BEHAVIORAL PROFILES (Feature Centroids) "
            f"<span class='info-icon' title='{html.escape(tooltip_note)}'>i</span></div>",
            unsafe_allow_html=True,
        )
        tab_line, tab_par = st.tabs(["Feature Centroids (Z-Score Profile)", "Zone Parallel Coordinates"])
        with tab_line:
            line_fig = build_centroid_line_chart(centroids_df, zones_df, selected_borough)
            st.plotly_chart(line_fig, width="stretch")
        with tab_par:
            par_fig = build_parallel_coordinates(zones_df)
            st.plotly_chart(par_fig, width="stretch")

    # --------------------------------------------------------------------------
    # Card 3: Full-Width Prescriptive Fleet Operations Table
    # --------------------------------------------------------------------------
    with st.container(border=True):
        st.markdown(
            "<div class='section-card-header'>PRESCRIPTIVE FLEET OPERATIONS</div>",
            unsafe_allow_html=True,
        )
        ops_df = build_operations_table(centroids_df, zones_df, selected_borough)
        st.markdown(render_operations_html(ops_df), unsafe_allow_html=True)

    # --------------------------------------------------------------------------
    # Collapsible Deep-Dive Validation & Zone Explorer
    # --------------------------------------------------------------------------
    with st.expander(
        f"Model Validation (Elbow Curve), 24-Hour Rhythm & Zone Explorer — {selected_period} | {int(kpi['total_cleaned_pickups']):,} cleaned trips",
        expanded=False,
    ):
        v_col1, v_col2 = st.columns(2)
        with v_col1:
            st.plotly_chart(build_elbow_chart(elbow_df), width="stretch")
        with v_col2:
            if not hourly_df.empty:
                st.plotly_chart(build_hourly_chart(hourly_df), width="stretch")
            else:
                st.info("Hourly profile data unavailable for this period.")

        st.markdown("#### Zone-Level Behavioral Function Vectors")
        explorer_cols = [
            "location_id",
            "borough",
            "zone_name",
            "cluster_id",
            "zone_group",
            "total_pickups",
            "total_dropoffs",
            "avg_daily_pickups",
            "pickup_dropoff_ratio",
            "avg_trip_distance",
            "avg_tip_pct",
            "weekday_rush_share",
            "late_night_weekend_share",
        ]
        explorer_df = zones_df[explorer_cols].copy()
        st.dataframe(
            explorer_df,
            width="stretch",
            hide_index=True,
            column_config={
                "location_id": "Zone ID",
                "borough": "Borough",
                "zone_name": "Zone Name",
                "cluster_id": "Cluster",
                "zone_group": "Zone Group",
                "total_pickups": st.column_config.NumberColumn("Pickups", format="%d"),
                "total_dropoffs": st.column_config.NumberColumn("Dropoffs", format="%d"),
                "avg_daily_pickups": st.column_config.NumberColumn("Daily Trips", format="%.1f"),
                "pickup_dropoff_ratio": st.column_config.NumberColumn("PU/DO Ratio", format="%.2f"),
                "avg_trip_distance": st.column_config.NumberColumn("Avg Dist (mi)", format="%.2f"),
                "avg_tip_pct": st.column_config.NumberColumn("Avg Tip %", format="%.1f%%"),
                "weekday_rush_share": st.column_config.NumberColumn("Weekday Rush %", format="%.1f%%"),
                "late_night_weekend_share": st.column_config.NumberColumn("Weekend Night %", format="%.1f%%"),
            },
        )
        csv_bytes = explorer_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Download Filtered Zone Clusters (CSV)",
            data=csv_bytes,
            file_name=f"zone_clusters_{selected_period.replace(' ', '_')}_{selected_algo.lower()}.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()
