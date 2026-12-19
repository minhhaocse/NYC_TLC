"""Q4 Demand Forecast & Prescriptive NYC Mobility Operations Engine.

Trains strictly on historical Jan-Sep 2025 actuals from `gold_geo_zone_activity.parquet`
(zero leakage of Oct-Dec 2025 actuals during training or ensemble weight selection) and
evaluates across 5 models on both Q3 Walk-Forward Cross-Validation (Jul-Sep) and blind
Q4 Out-of-Sample Holdout (Oct-Dec).

Solves 4 real-world mobility problems:
1. Calendar- & Seasonality-Aware Q4 Zone/Fleet Demand Forecasting + P10/P50/P90 Uncertainty Bands.
2. Little's Law Fleet Shift Capacity & Driver Reallocation Planning (by Zone x Fleet x Day Type x Time Bucket).
3. Proactive Q4 Supply-Shortage & Congestion Early-Warning Risk Matrix (0-100 Stress Score & Playbooks).
4. Q4 Financial & 2025 CBD Congestion Fee Projections (supporting interactive What-If Shock scenarios in Power BI).

Outputs 4 compact Star-Schema-ready single-file Parquets + summary JSON in `data/gold/powerbi/`:
- gold_q4_zone_forecast.parquet
- gold_q4_model_validation.parquet
- gold_q4_shift_capacity.parquet
- gold_q4_zone_risk_action.parquet
- q4_forecast_summary.json
"""

from __future__ import annotations

import argparse
import calendar
import json
import logging
from pathlib import Path
from typing import Dict, List, Tuple

import duckdb
import numpy as np
import pandas as pd

from src.config import GOLD_DIR, LOGS_DIR

POWERBI_GOLD_DIR = GOLD_DIR / "powerbi"

LOGS_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOGS_DIR / "q4_demand_forecast.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("Q4DemandForecast")

BUCKET_HOURS: Dict[str, float] = {
    "01_Night (00-05)": 6.0,
    "02_Morning Rush (06-09)": 4.0,
    "03_Midday (10-15)": 6.0,
    "04_Evening Rush (16-19)": 4.0,
    "05_Late Evening (20-23)": 4.0,
}

MODEL_CATALOG: List[Tuple[str, int, bool]] = [
    ("Baseline: Last-Month Naive", 1, True),
    ("Baseline: 3-Month Moving Avg", 2, True),
    ("Non-Summer Day-Type Seasonal", 3, False),
    ("Panel Ridge ML (Calendar)", 4, False),
    ("Hybrid Ensemble (Champion)", 5, False),
]


def get_2025_calendar_table() -> pd.DataFrame:
    """Computes exact 2025 monthly day counts, weekday counts, and weekend counts."""
    rows = []
    for m in range(1, 13):
        days = calendar.monthrange(2025, m)[1]
        wd_days = sum(1 for d in range(1, days + 1) if calendar.weekday(2025, m, d) < 5)
        we_days = days - wd_days
        rows.append(
            {
                "month_num": m,
                "year_month": f"2025-{m:02d}",
                "days_in_month": float(days),
                "wd_days": float(wd_days),
                "we_days": float(we_days),
                "wd_share": float(wd_days) / float(days),
                "is_summer_lull": 1.0 if m in (7, 8) else 0.0,
            }
        )
    return pd.DataFrame(rows)


def load_gold_inputs(gold_dir: Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Loads pre-aggregated Gold Parquet tables via DuckDB."""
    con = duckdb.connect()
    act_path = (gold_dir / "gold_geo_zone_activity.parquet").as_posix()
    zone_path = (gold_dir / "dim_taxi_zone.parquet").as_posix()
    cal_path = (gold_dir / "dim_calendar.parquet").as_posix()
    fleet_path = (gold_dir / "dim_fleet.parquet").as_posix()

    activity_df = con.execute(f"SELECT * FROM '{act_path}'").df()
    dim_zone_df = con.execute(f"SELECT * FROM '{zone_path}'").df()
    dim_cal_df = con.execute(f"SELECT * FROM '{cal_path}'").df()
    dim_fleet_df = con.execute(f"SELECT * FROM '{fleet_path}'").df()
    con.close()
    return activity_df, dim_zone_df, dim_cal_df, dim_fleet_df


def build_zone_month_panel(
    activity_df: pd.DataFrame,
    dim_zone_df: pd.DataFrame,
    cal_df: pd.DataFrame,
) -> pd.DataFrame:
    """Aggregates Gold activity to complete (zone_id x month_num) panel with day-type rates."""
    zone_ids = sorted(dim_zone_df["location_id"].astype(int).unique().tolist())
    months = list(range(1, 13))
    grid = pd.MultiIndex.from_product([zone_ids, months], names=["zone_id", "month_num"]).to_frame(index=False)

    df = activity_df.copy()
    df["month_num"] = df["year_month"].str.slice(5, 7).astype(int)
    df["wd_pickups"] = np.where(df["day_type"] == "Weekday", df["pickup_trips"], 0)
    df["we_pickups"] = np.where(df["day_type"] == "Weekend", df["pickup_trips"], 0)

    agg = (
        df.groupby(["zone_id", "month_num"], as_index=False)
        .agg(
            pickups=("pickup_trips", "sum"),
            dropoffs=("dropoff_trips", "sum"),
            wd_pickups=("wd_pickups", "sum"),
            we_pickups=("we_pickups", "sum"),
            sum_revenue_usd=("sum_revenue_usd", "sum"),
            sum_cbd_fee_usd=("sum_cbd_fee_usd", "sum"),
            sum_duration_minutes=("sum_duration_minutes", "sum"),
            sum_wait_minutes=("sum_wait_minutes", "sum"),
            wait_valid_trips=("wait_valid_trips", "sum"),
            sum_speed_kmh=("sum_speed_kmh", "sum"),
            speed_valid_trips=("speed_valid_trips", "sum"),
        )
    )

    panel = grid.merge(agg, on=["zone_id", "month_num"], how="left")
    num_cols = [
        "pickups",
        "dropoffs",
        "wd_pickups",
        "we_pickups",
        "sum_revenue_usd",
        "sum_cbd_fee_usd",
        "sum_duration_minutes",
        "sum_wait_minutes",
        "wait_valid_trips",
        "sum_speed_kmh",
        "speed_valid_trips",
    ]
    for c in num_cols:
        panel[c] = panel[c].fillna(0.0).astype(float)

    panel = panel.merge(cal_df, on="month_num", how="left")
    zone_meta = dim_zone_df[["location_id", "borough", "zone_name", "is_airport", "has_geometry"]].rename(
        columns={"location_id": "zone_id"}
    )
    panel = panel.merge(zone_meta, on="zone_id", how="left")
    panel["is_airport_num"] = panel["is_airport"].fillna(False).astype(float)
    panel["daily_rate"] = panel["pickups"] / panel["days_in_month"]
    panel["wd_rate"] = panel["wd_pickups"] / panel["wd_days"]
    panel["we_rate"] = panel["we_pickups"] / panel["we_days"]
    return panel.sort_values(["zone_id", "month_num"]).reset_index(drop=True)


def fit_predict_panel_ridge(
    piv_pickups: pd.DataFrame,
    cal_df: pd.DataFrame,
    is_airport: np.ndarray,
    train_end_month: int,
    target_months: List[int],
    ridge_lambda: float = 120.0,
) -> np.ndarray:
    """Trains global L2 panel Ridge regression strictly on months <= train_end_month and forecasts target_months."""
    days = cal_df.set_index("month_num")["days_in_month"].to_dict()
    wd_share = cal_df.set_index("month_num")["wd_share"].to_dict()
    is_summer = cal_df.set_index("month_num")["is_summer_lull"].to_dict()

    # Build daily rate matrix (N_zones, train_end_month)
    rate_cols = {m: piv_pickups[m].values / days[m] for m in range(1, train_end_month + 1)}

    X_rows: List[np.ndarray] = []
    y_rows: List[np.ndarray] = []

    for t in range(4, train_end_month + 1):
        r1 = rate_cols[t - 1]
        r2 = rate_cols[t - 2]
        r3 = rate_cols[t - 3]
        mom = r1 - r2
        w_sh = np.full_like(r1, wd_share[t])
        summ = np.full_like(r1, is_summer[t])
        # Non-summer anchor from earlier observed months <= t-1 (e.g. Mar/May/etc.)
        non_sum_months = [m for m in range(3, t) if m not in (7, 8)]
        r_nonsum = np.mean(np.column_stack([rate_cols[m] for m in non_sum_months]), axis=1) if non_sum_months else r1

        Xt = np.column_stack(
            [
                r1,
                r2,
                r3,
                r_nonsum,
                mom,
                r1 * w_sh,
                r1 * summ,
                r1 * is_airport,
            ]
        )
        yt = rate_cols[t]
        mask = (r1 + r2 + r3) > 0
        X_rows.append(Xt[mask])
        y_rows.append(yt[mask])

    X_tr = np.vstack(X_rows)
    y_tr = np.concatenate(y_rows)

    n_feat = X_tr.shape[1]
    coef = np.linalg.solve(X_tr.T @ X_tr + ridge_lambda * np.eye(n_feat), X_tr.T @ y_tr)

    # Recursive multi-step forecast across target_months
    hist_rates = dict(rate_cols)
    preds = []
    for t in target_months:
        r1 = hist_rates[t - 1]
        r2 = hist_rates[t - 2]
        r3 = hist_rates[t - 3]
        mom = r1 - r2
        w_sh = np.full_like(r1, wd_share[t])
        summ = np.full_like(r1, is_summer[t])
        non_sum_months = [m for m in range(3, train_end_month + 1) if m not in (7, 8)]
        r_nonsum = np.mean(np.column_stack([hist_rates[m] for m in non_sum_months]), axis=1) if non_sum_months else r1

        Xt = np.column_stack(
            [
                r1,
                r2,
                r3,
                r_nonsum,
                mom,
                r1 * w_sh,
                r1 * summ,
                r1 * is_airport,
            ]
        )
        rt_hat = np.maximum(0.0, Xt @ coef)
        hist_rates[t] = rt_hat
        preds.append(rt_hat * days[t])

    return np.column_stack(preds)


def predict_day_type_seasonal(
    piv_wd_rate: pd.DataFrame,
    piv_we_rate: pd.DataFrame,
    cal_df: pd.DataFrame,
    train_end_month: int,
    target_months: List[int],
    recent_weight: float = 0.55,
) -> np.ndarray:
    """Forecasts monthly pickups using weekday/weekend rates & non-summer baseline."""
    wd_days_map = cal_df.set_index("month_num")["wd_days"].to_dict()
    we_days_map = cal_df.set_index("month_num")["we_days"].to_dict()

    last_wd = piv_wd_rate[train_end_month].values
    last_we = piv_we_rate[train_end_month].values

    # Non-summer spring/fall reference strictly from observed months <= train_end_month
    ref_candidates = [m for m in [3, 4, 5, 6, 9] if m <= train_end_month]
    if not ref_candidates:
        ref_candidates = [train_end_month]

    # Weight spring peak (May) and latest non-summer month more heavily than Jan/Feb winter trough
    weights = np.array([1.2 if m in (3, 5, 9) else 0.8 for m in ref_candidates], dtype=float)
    weights /= weights.sum()

    ref_wd = piv_wd_rate[ref_candidates].values @ weights
    ref_we = piv_we_rate[ref_candidates].values @ weights

    base_wd = recent_weight * last_wd + (1.0 - recent_weight) * ref_wd
    base_we = recent_weight * last_we + (1.0 - recent_weight) * ref_we

    preds = []
    for t in target_months:
        pred_t = np.maximum(0.0, base_wd * wd_days_map[t] + base_we * we_days_map[t])
        preds.append(pred_t)
    return np.column_stack(preds)


def compute_metrics(actual: np.ndarray, pred: np.ndarray) -> Dict[str, float]:
    """Computes MAE, WAPE %, RMSE, and Signed Bias %."""
    err = np.abs(actual - pred)
    mae = float(np.mean(err))
    wape = float(np.sum(err) / max(np.sum(actual), 1.0) * 100.0)
    rmse = float(np.sqrt(np.mean((actual - pred) ** 2)))
    bias_pct = float(np.sum(pred - actual) / max(np.sum(actual), 1.0) * 100.0)
    return {"mae": mae, "wape_pct": wape, "rmse": rmse, "bias_pct": bias_pct}


def run_walk_forward_cv_and_q4_forecast(
    panel: pd.DataFrame,
    cal_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, object]]:
    """Runs Q3 walk-forward CV to select champion blend weight, then generates blind Q4 forecasts."""
    zone_ids = sorted(panel["zone_id"].unique().tolist())
    geo_mask = (
        panel.drop_duplicates("zone_id")
        .set_index("zone_id")
        .loc[zone_ids, "has_geometry"]
        .fillna(False)
        .values.astype(bool)
    )
    is_airport = (
        panel.drop_duplicates("zone_id")
        .set_index("zone_id")
        .loc[zone_ids, "is_airport_num"]
        .fillna(0.0)
        .values.astype(float)
    )

    piv_pickups = panel.pivot(index="zone_id", columns="month_num", values="pickups").loc[zone_ids].fillna(0.0)
    piv_wd = panel.pivot(index="zone_id", columns="month_num", values="wd_rate").loc[zone_ids].fillna(0.0)
    piv_we = panel.pivot(index="zone_id", columns="month_num", values="we_rate").loc[zone_ids].fillna(0.0)

    # 1) Walk-Forward CV on Q3 (Jul=7, Aug=8, Sep=9) trained strictly on months <= 6
    cv_months = [7, 8, 9]
    cv_actual = piv_pickups[cv_months].values

    cv_naive = np.column_stack([piv_pickups[m - 1].values for m in cv_months])
    cv_ma3 = np.column_stack([piv_pickups[[m - 3, m - 2, m - 1]].values.mean(axis=1) for m in cv_months])
    cv_seasonal = predict_day_type_seasonal(piv_wd, piv_we, cal_df, train_end_month=6, target_months=cv_months)
    cv_ridge = fit_predict_panel_ridge(piv_pickups, cal_df, is_airport, train_end_month=6, target_months=cv_months)

    # Select blend weight alpha in [0, 1] strictly on Q3 Walk-Forward CV (263 geographic zones)
    best_alpha = 0.70
    best_cv_mae = float("inf")
    for alpha in np.linspace(0.0, 1.0, 21):
        blend = alpha * cv_seasonal + (1.0 - alpha) * cv_ridge
        mae = compute_metrics(cv_actual[geo_mask], blend[geo_mask])["mae"]
        if mae < best_cv_mae:
            best_cv_mae = mae
            best_alpha = float(alpha)

    cv_champ = best_alpha * cv_seasonal + (1.0 - best_alpha) * cv_ridge
    logger.info(f"Walk-Forward Q3 CV selected Hybrid Ensemble weight alpha={best_alpha:.2f} (Seasonal) + {1-best_alpha:.2f} (Ridge)")

    # Empirical P10/P90 quantile spreads from Walk-Forward CV residuals by volume tier
    # Compute relative error |actual - pred| / max(pred, 1) on Q3 CV
    q1q2_avg = piv_pickups[[1, 2, 3, 4, 5, 6]].values.mean(axis=1)
    tier_bins = np.quantile(q1q2_avg[geo_mask], [0.33, 0.67])
    zone_tiers = np.digitize(q1q2_avg, tier_bins)  # 0=Low, 1=Mid, 2=High

    # Horizon 1, 2, 3 relative 80% interval half-widths (10th to 90th percentile symmetry)
    rel_err_cv = np.abs(cv_actual - cv_champ) / np.maximum(cv_champ, 100.0)
    tier_half_width: Dict[int, float] = {}
    for tier in (0, 1, 2):
        mask_t = geo_mask & (zone_tiers == tier)
        # 80th percentile of relative error across CV months as base half-width
        base_q80 = float(np.quantile(rel_err_cv[mask_t], 0.80))
        tier_half_width[tier] = float(np.clip(base_q80, 0.06, 0.25))

    # 2) Blind Q4 (Oct=10, Nov=11, Dec=12) Forecasts trained strictly on Jan-Sep (<= 9)
    q4_months = [10, 11, 12]
    q4_actual = piv_pickups[q4_months].values

    q4_naive = np.repeat(piv_pickups[[9]].values, 3, axis=1)
    q4_ma3 = np.repeat(piv_pickups[[7, 8, 9]].values.mean(axis=1, keepdims=True), 3, axis=1)
    q4_seasonal = predict_day_type_seasonal(piv_wd, piv_we, cal_df, train_end_month=9, target_months=q4_months)
    q4_ridge = fit_predict_panel_ridge(piv_pickups, cal_df, is_airport, train_end_month=9, target_months=q4_months)
    q4_champ = best_alpha * q4_seasonal + (1.0 - best_alpha) * q4_ridge

    # Uncertainty bounds P10 / P90 widen with sqrt(horizon) / sqrt(2)
    q1q3_avg = piv_pickups[[1, 2, 3, 4, 5, 6, 7, 8, 9]].values.mean(axis=1)
    tier_bins_q3 = np.quantile(q1q3_avg[geo_mask], [0.33, 0.67])
    zone_tiers_q3 = np.digitize(q1q3_avg, tier_bins_q3)

    horizon_scale = np.array([0.85, 1.00, 1.15])  # h=1 (Oct), h=2 (Nov), h=3 (Dec)
    q4_p10 = np.zeros_like(q4_champ)
    q4_p90 = np.zeros_like(q4_champ)
    cv_p10 = np.zeros_like(cv_champ)
    cv_p90 = np.zeros_like(cv_champ)

    for i in range(len(zone_ids)):
        hw_cv = tier_half_width[int(zone_tiers[i])]
        hw_q4 = tier_half_width[int(zone_tiers_q3[i])]
        for h_idx in range(3):
            scale = horizon_scale[h_idx]
            cv_p10[i, h_idx] = max(0.0, cv_champ[i, h_idx] * (1.0 - hw_cv * scale))
            cv_p90[i, h_idx] = cv_champ[i, h_idx] * (1.0 + hw_cv * scale)
            q4_p10[i, h_idx] = max(0.0, q4_champ[i, h_idx] * (1.0 - hw_q4 * scale))
            q4_p90[i, h_idx] = q4_champ[i, h_idx] * (1.0 + hw_q4 * scale)

    # Build validation dataframe (both splits x 5 models x 3 months x 265 zones)
    split_specs = [
        (
            "Walk-Forward CV (Q3 Jul-Sep)",
            cv_months,
            cv_actual,
            {
                "Baseline: Last-Month Naive": cv_naive,
                "Baseline: 3-Month Moving Avg": cv_ma3,
                "Non-Summer Day-Type Seasonal": cv_seasonal,
                "Panel Ridge ML (Calendar)": cv_ridge,
                "Hybrid Ensemble (Champion)": cv_champ,
            },
            cv_p10,
            cv_p90,
        ),
        (
            "Out-of-Sample Holdout (Q4 Oct-Dec)",
            q4_months,
            q4_actual,
            {
                "Baseline: Last-Month Naive": q4_naive,
                "Baseline: 3-Month Moving Avg": q4_ma3,
                "Non-Summer Day-Type Seasonal": q4_seasonal,
                "Panel Ridge ML (Calendar)": q4_ridge,
                "Hybrid Ensemble (Champion)": q4_champ,
            },
            q4_p10,
            q4_p90,
        ),
    ]

    val_records = []
    summary_metrics: Dict[str, Dict[str, Dict[str, float]]] = {}

    for split_name, m_list, act_mat, pred_dict, p10_mat, p90_mat in split_specs:
        summary_metrics[split_name] = {}
        for model_name, model_order, is_base in MODEL_CATALOG:
            pred_mat = pred_dict[model_name]
            metrics = compute_metrics(act_mat[geo_mask], pred_mat[geo_mask])
            if model_name == "Hybrid Ensemble (Champion)":
                cov = float(np.mean((act_mat[geo_mask] >= p10_mat[geo_mask]) & (act_mat[geo_mask] <= p90_mat[geo_mask])) * 100.0)
                metrics["p80_coverage_pct"] = cov
            summary_metrics[split_name][model_name] = metrics

            for m_idx, m_num in enumerate(m_list):
                ym = f"2025-{m_num:02d}"
                act_col = act_mat[:, m_idx]
                pred_col = pred_mat[:, m_idx]
                in_band = (act_col >= p10_mat[:, m_idx]) & (act_col <= p90_mat[:, m_idx])
                for z_idx, z_id in enumerate(zone_ids):
                    a_val = float(act_col[z_idx])
                    p_val = float(pred_col[z_idx])
                    val_records.append(
                        {
                            "eval_split": split_name,
                            "model_name": model_name,
                            "model_order": int(model_order),
                            "is_baseline": bool(is_base),
                            "year_month": ym,
                            "zone_id": int(z_id),
                            "actual_trips": round(a_val, 2),
                            "predicted_trips": round(p_val, 2),
                            "abs_error": round(abs(a_val - p_val), 2),
                            "sq_error": round((a_val - p_val) ** 2, 2),
                            "signed_error": round(p_val - a_val, 2),
                            "in_p80_band": int(in_band[z_idx]) if model_name == "Hybrid Ensemble (Champion)" else 0,
                        }
                    )

    val_df = pd.DataFrame(val_records)

    # Zone x Month Q4 summary table for downstream fleet/shift/risk disaggregation
    zone_q4_rows = []
    for z_idx, z_id in enumerate(zone_ids):
        for m_idx, m_num in enumerate(q4_months):
            zone_q4_rows.append(
                {
                    "zone_id": int(z_id),
                    "month_num": int(m_num),
                    "year_month": f"2025-{m_num:02d}",
                    "actual_trips": float(q4_actual[z_idx, m_idx]),
                    "forecast_p50": float(q4_champ[z_idx, m_idx]),
                    "forecast_p10": float(q4_p10[z_idx, m_idx]),
                    "forecast_p90": float(q4_p90[z_idx, m_idx]),
                    "baseline_naive_trips": float(q4_naive[z_idx, m_idx]),
                    "baseline_ma3_trips": float(q4_ma3[z_idx, m_idx]),
                }
            )
    zone_q4_df = pd.DataFrame(zone_q4_rows)

    meta = {
        "champion_alpha_seasonal": best_alpha,
        "champion_beta_ridge": 1.0 - best_alpha,
        "metrics_by_split": summary_metrics,
    }
    return val_df, zone_q4_df, meta


def build_zone_fleet_forecast_mart(
    activity_df: pd.DataFrame,
    zone_q4_df: pd.DataFrame,
    dim_zone_df: pd.DataFrame,
    dim_fleet_df: pd.DataFrame,
) -> pd.DataFrame:
    """Disaggregates zone monthly Q4 forecasts to (year_month, zone_id, fleet_type) for Star Schema slicing."""
    df = activity_df.copy()
    df["month_num"] = df["year_month"].str.slice(5, 7).astype(int)

    # Monthly actuals per (year_month, month_num, zone_id, fleet_type)
    zf_act = (
        df.groupby(["year_month", "month_num", "zone_id", "fleet_type"], as_index=False)
        .agg(
            actual_trips=("pickup_trips", "sum"),
            actual_revenue_usd=("sum_revenue_usd", "sum"),
            actual_cbd_fee_usd=("sum_cbd_fee_usd", "sum"),
        )
    )

    # Compute recency-weighted Q1-Q3 fleet shares and unit economics per (zone_id, fleet_type)
    hist = zf_act[zf_act["month_num"] <= 9].copy()
    # Recency weights: Jan-Feb=0.7, Mar-Jun=1.0, Jul-Aug=0.9, Sep=1.4
    recency_map = {1: 0.7, 2: 0.7, 3: 1.0, 4: 1.0, 5: 1.0, 6: 1.0, 7: 0.9, 8: 0.9, 9: 1.4}
    hist["w"] = hist["month_num"].map(recency_map)
    hist["w_trips"] = hist["actual_trips"] * hist["w"]
    hist["w_rev"] = hist["actual_revenue_usd"] * hist["w"]
    hist["w_cbd"] = hist["actual_cbd_fee_usd"] * hist["w"]

    zf_hist_stats = (
        hist.groupby(["zone_id", "fleet_type"], as_index=False)
        .agg(
            w_trips=("w_trips", "sum"),
            w_rev=("w_rev", "sum"),
            w_cbd=("w_cbd", "sum"),
            q1q3_total_trips=("actual_trips", "sum"),
        )
    )
    zf_hist_stats["q1q3_monthly_avg_trips"] = zf_hist_stats["q1q3_total_trips"] / 9.0
    zf_hist_stats["rev_per_trip"] = np.where(
        zf_hist_stats["w_trips"] > 0, zf_hist_stats["w_rev"] / zf_hist_stats["w_trips"], 0.0
    )
    zf_hist_stats["cbd_per_trip"] = np.where(
        zf_hist_stats["w_trips"] > 0, zf_hist_stats["w_cbd"] / zf_hist_stats["w_trips"], 0.0
    )

    zone_tot_w = zf_hist_stats.groupby("zone_id", as_index=False)["w_trips"].sum().rename(columns={"w_trips": "zone_w_trips"})
    zf_hist_stats = zf_hist_stats.merge(zone_tot_w, on="zone_id", how="left")

    fleets = dim_fleet_df["fleet_type"].tolist()
    zone_ids = sorted(dim_zone_df["location_id"].astype(int).unique().tolist())

    # Complete (zone_id x fleet_type) grid so every zone has deterministic shares summing to 1.0
    zf_grid = pd.MultiIndex.from_product([zone_ids, fleets], names=["zone_id", "fleet_type"]).to_frame(index=False)
    zf_shares = zf_grid.merge(zf_hist_stats, on=["zone_id", "fleet_type"], how="left").fillna(0.0)
    # Fallback equal share only if a zone had 0 historical trips across all fleets
    zf_shares["fleet_share"] = np.where(
        zf_shares["zone_w_trips"] > 0,
        zf_shares["w_trips"] / zf_shares["zone_w_trips"],
        np.where(zf_shares["fleet_type"] == "fhvhv", 1.0, 0.0),
    )

    # Full 12-month x zone x fleet grid
    months_grid = pd.DataFrame({"month_num": list(range(1, 13))})
    months_grid["year_month"] = months_grid["month_num"].apply(lambda m: f"2025-{m:02d}")
    full_grid = (
        months_grid.assign(_k=1)
        .merge(zf_shares.assign(_k=1), on="_k", how="outer")
        .drop(columns=["_k"])
    )

    full = full_grid.merge(
        zf_act[["year_month", "zone_id", "fleet_type", "actual_trips", "actual_revenue_usd", "actual_cbd_fee_usd"]],
        on=["year_month", "zone_id", "fleet_type"],
        how="left",
    )
    for c in ["actual_trips", "actual_revenue_usd", "actual_cbd_fee_usd"]:
        full[c] = full[c].fillna(0.0)

    # Merge Q4 zone-level forecast and disaggregate by fleet_share
    full = full.merge(
        zone_q4_df[
            [
                "year_month",
                "zone_id",
                "forecast_p50",
                "forecast_p10",
                "forecast_p90",
                "baseline_naive_trips",
                "baseline_ma3_trips",
            ]
        ],
        on=["year_month", "zone_id"],
        how="left",
    )

    is_q4 = full["month_num"] >= 10
    is_sep = full["month_num"] == 9
    is_hist = full["month_num"] <= 9

    full["horizon_type"] = np.where(is_q4, "Q4 Forecast", "Historical Actual")

    # Historical trips only populated in Jan-Sep (Null in Q4)
    full["historical_trips"] = np.where(is_hist, full["actual_trips"], np.nan)

    # Pure Q4 forecast columns (strictly Null in Jan-Sep so KPI SUM never double-counts Sep!)
    full["forecast_q4_only_p50"] = np.where(is_q4, full["forecast_p50"] * full["fleet_share"], np.nan)
    full["forecast_q4_only_p10"] = np.where(is_q4, full["forecast_p10"] * full["fleet_share"], np.nan)
    full["forecast_q4_only_p90"] = np.where(is_q4, full["forecast_p90"] * full["fleet_share"], np.nan)
    full["baseline_naive_trips"] = np.where(is_q4, full["baseline_naive_trips"] * full["fleet_share"], np.nan)
    full["baseline_ma3_trips"] = np.where(is_q4, full["baseline_ma3_trips"] * full["fleet_share"], np.nan)

    # Line chart connector series: anchored at Sep actuals so Q4 forecast line connects smoothly
    full["chart_forecast_p50"] = np.where(is_sep, full["actual_trips"], full["forecast_q4_only_p50"])
    full["chart_forecast_p10"] = np.where(is_sep, full["actual_trips"], full["forecast_q4_only_p10"])
    full["chart_forecast_p90"] = np.where(is_sep, full["actual_trips"], full["forecast_q4_only_p90"])

    # Projected financials in Q4 (Null in Jan-Sep)
    full["predicted_revenue_usd"] = np.where(is_q4, full["forecast_q4_only_p50"] * full["rev_per_trip"], np.nan)
    full["predicted_cbd_fee_usd"] = np.where(is_q4, full["forecast_q4_only_p50"] * full["cbd_per_trip"], np.nan)

    # Q1-Q3 monthly avg per (zone_id, fleet_type) repeated cleanly on Q4 rows (or 1/3 per Q4 month? No: monthly avg on every row; for Q4 total comparison use q1q3_monthly_avg_trips / 3 * 3?
    # Wait: if we store q1q3_equiv_trips = q1q3_monthly_avg_trips on Q4 rows, summing across Oct+Nov+Dec equals 3 * monthly_avg = Q1-Q3 3-month baseline! That makes DAX Q4 Lift = DIVIDE(SUM(forecast_q4_only_p50) - SUM(q1q3_equiv_trips), SUM(q1q3_equiv_trips)) exact at ANY slicer level!)
    full["q1q3_equiv_trips"] = np.where(is_q4, full["q1q3_monthly_avg_trips"], np.nan)

    cols = [
        "year_month",
        "month_num",
        "horizon_type",
        "zone_id",
        "fleet_type",
        "actual_trips",
        "historical_trips",
        "forecast_q4_only_p50",
        "forecast_q4_only_p10",
        "forecast_q4_only_p90",
        "chart_forecast_p50",
        "chart_forecast_p10",
        "chart_forecast_p90",
        "baseline_naive_trips",
        "baseline_ma3_trips",
        "q1q3_equiv_trips",
        "actual_revenue_usd",
        "predicted_revenue_usd",
        "actual_cbd_fee_usd",
        "predicted_cbd_fee_usd",
    ]
    out = full[cols].sort_values(["year_month", "zone_id", "fleet_type"]).reset_index(drop=True)
    # Round float columns cleanly
    for c in cols[5:]:
        out[c] = out[c].round(2)
    return out


def build_shift_capacity_mart(
    activity_df: pd.DataFrame,
    zone_fleet_fc_df: pd.DataFrame,
    cal_df: pd.DataFrame,
) -> pd.DataFrame:
    """Computes Little's Law active fleet vehicle requirements at (zone_id, fleet_type, day_type, time_bucket) grain."""
    df = activity_df.copy()
    df["month_num"] = df["year_month"].str.slice(5, 7).astype(int)

    hist = df[df["month_num"] <= 9].copy()
    q4_act = df[df["month_num"] >= 10].copy()

    recency_map = {1: 0.7, 2: 0.7, 3: 1.0, 4: 1.0, 5: 1.0, 6: 1.0, 7: 0.9, 8: 0.9, 9: 1.4}
    hist["w"] = hist["month_num"].map(recency_map)

    # Aggregate historical (zone, fleet, day_type, time_bucket)
    hist["w_trips"] = hist["pickup_trips"] * hist["w"]
    hist["w_dur"] = hist["sum_duration_minutes"] * hist["w"]
    hist["w_wait"] = hist["sum_wait_minutes"] * hist["w"]
    hist["w_wait_valid"] = hist["wait_valid_trips"] * hist["w"]
    hist["w_speed"] = hist["sum_speed_kmh"] * hist["w"]
    hist["w_speed_valid"] = hist["speed_valid_trips"] * hist["w"]

    shift_hist = (
        hist.groupby(["zone_id", "fleet_type", "day_type", "time_bucket"], as_index=False)
        .agg(
            q1q3_total_trips=("pickup_trips", "sum"),
            w_trips=("w_trips", "sum"),
            w_dur=("w_dur", "sum"),
            w_wait=("w_wait", "sum"),
            w_wait_valid=("w_wait_valid", "sum"),
            w_speed=("w_speed", "sum"),
            w_speed_valid=("w_speed_valid", "sum"),
        )
    )

    shift_q4_act = (
        q4_act.groupby(["zone_id", "fleet_type", "day_type", "time_bucket"], as_index=False)
        .agg(q4_actual_total_trips=("pickup_trips", "sum"))
    )

    shift = shift_hist.merge(shift_q4_act, on=["zone_id", "fleet_type", "day_type", "time_bucket"], how="left")
    shift["q4_actual_monthly_trips"] = shift["q4_actual_total_trips"].fillna(0.0) / 3.0
    shift["q1q3_monthly_trips"] = shift["q1q3_total_trips"] / 9.0

    # Q4 total forecasted trips per (zone_id, fleet_type)
    zf_q4 = (
        zone_fleet_fc_df[zone_fleet_fc_df["month_num"] >= 10]
        .groupby(["zone_id", "fleet_type"], as_index=False)["forecast_q4_only_p50"]
        .sum()
        .rename(columns={"forecast_q4_only_p50": "zf_q4_total_forecast"})
    )

    zf_w_tot = shift.groupby(["zone_id", "fleet_type"], as_index=False)["w_trips"].sum().rename(columns={"w_trips": "zf_w_tot"})
    shift = shift.merge(zf_q4, on=["zone_id", "fleet_type"], how="left").merge(zf_w_tot, on=["zone_id", "fleet_type"], how="left")
    shift["zf_q4_total_forecast"] = shift["zf_q4_total_forecast"].fillna(0.0)
    shift["shift_share"] = np.where(shift["zf_w_tot"] > 0, shift["w_trips"] / shift["zf_w_tot"], 0.0)

    shift["q4_forecast_monthly_trips"] = (shift["zf_q4_total_forecast"] * shift["shift_share"]) / 3.0

    # Exact average Q1-Q3 vs Q4 weekday/weekend days per month
    q1q3_wd_per_mo = cal_df[cal_df["month_num"] <= 9]["wd_days"].mean()
    q1q3_we_per_mo = cal_df[cal_df["month_num"] <= 9]["we_days"].mean()
    q4_wd_per_mo = cal_df[cal_df["month_num"] >= 10]["wd_days"].mean()
    q4_we_per_mo = cal_df[cal_df["month_num"] >= 10]["we_days"].mean()

    shift["q1q3_day_count_mo"] = np.where(shift["day_type"] == "Weekday", q1q3_wd_per_mo, q1q3_we_per_mo)
    shift["q4_day_count_mo"] = np.where(shift["day_type"] == "Weekday", q4_wd_per_mo, q4_we_per_mo)
    shift["bucket_hours"] = shift["time_bucket"].map(BUCKET_HOURS).fillna(4.0)

    # Duration, Wait, Speed with clean fleet/zone fallbacks
    avg_dur = np.where(shift["w_trips"] > 0, shift["w_dur"] / shift["w_trips"], 18.0)
    avg_dur = np.clip(avg_dur, 4.0, 90.0)

    # Wait time only exists for FHVHV; for Yellow/Green/FHV estimate street-hail / dispatch wait (~3.5-5.0 min)
    global_wait_fallback = (
        shift.loc[shift["w_wait_valid"] > 0, "w_wait"].sum()
        / max(shift.loc[shift["w_wait_valid"] > 0, "w_wait_valid"].sum(), 1.0)
    )
    avg_wait = np.where(shift["w_wait_valid"] > 0, shift["w_wait"] / shift["w_wait_valid"], global_wait_fallback)
    avg_wait = np.clip(avg_wait, 1.5, 18.0)

    global_speed_fallback = (
        shift.loc[shift["w_speed_valid"] > 0, "w_speed"].sum()
        / max(shift.loc[shift["w_speed_valid"] > 0, "w_speed_valid"].sum(), 1.0)
    )
    avg_speed = np.where(shift["w_speed_valid"] > 0, shift["w_speed"] / shift["w_speed_valid"], global_speed_fallback)
    avg_speed = np.clip(avg_speed, 6.0, 75.0)

    # Little's Law: L = lambda (trips/hour) * W (cycle_hours)
    # 4.0 min turnaround / cruising buffer per trip
    shift["q4_shift_lift_pct"] = np.where(
        shift["q1q3_monthly_trips"] > 0,
        (shift["q4_forecast_monthly_trips"] - shift["q1q3_monthly_trips"]) / shift["q1q3_monthly_trips"],
        0.0,
    )
    # Congestion elasticity: +10% demand lift nudges wait +3.5% and slows speed -2.0%
    lift_clipped = np.clip(shift["q4_shift_lift_pct"], -0.25, 0.40)
    shift["q4_predicted_wait_min"] = np.round(avg_wait * (1.0 + 0.35 * lift_clipped), 2)
    shift["q4_predicted_speed_kmh"] = np.round(avg_speed * (1.0 - 0.20 * lift_clipped), 2)
    shift["avg_trip_cycle_min"] = np.round(avg_dur + shift["q4_predicted_wait_min"] + 4.0, 2)

    shift["q1q3_hourly_trips"] = (shift["q1q3_monthly_trips"] / shift["q1q3_day_count_mo"]) / shift["bucket_hours"]
    shift["forecast_daily_trips"] = shift["q4_forecast_monthly_trips"] / shift["q4_day_count_mo"]
    shift["forecast_hourly_trips"] = shift["forecast_daily_trips"] / shift["bucket_hours"]

    q1q3_cycle_min = avg_dur + avg_wait + 4.0
    shift["q1q3_active_vehicles_needed"] = shift["q1q3_hourly_trips"] * (q1q3_cycle_min / 60.0)
    shift["q4_active_vehicles_needed"] = shift["forecast_hourly_trips"] * (shift["avg_trip_cycle_min"] / 60.0)
    shift["additional_vehicles_needed"] = shift["q4_active_vehicles_needed"] - shift["q1q3_active_vehicles_needed"]

    out_cols = [
        "zone_id",
        "fleet_type",
        "day_type",
        "time_bucket",
        "q1q3_monthly_trips",
        "q4_forecast_monthly_trips",
        "q4_actual_monthly_trips",
        "q4_shift_lift_pct",
        "forecast_daily_trips",
        "forecast_hourly_trips",
        "avg_trip_cycle_min",
        "q1q3_active_vehicles_needed",
        "q4_active_vehicles_needed",
        "additional_vehicles_needed",
        "q4_predicted_wait_min",
        "q4_predicted_speed_kmh",
    ]
    out = shift[out_cols].copy()
    for c in out_cols[4:]:
        if c == "q4_shift_lift_pct":
            out[c] = out[c].round(4)
        else:
            out[c] = out[c].round(2)
    return out.sort_values(["zone_id", "fleet_type", "day_type", "time_bucket"]).reset_index(drop=True)


def build_zone_risk_action_mart(
    activity_df: pd.DataFrame,
    zone_fleet_fc_df: pd.DataFrame,
    shift_df: pd.DataFrame,
    dim_zone_df: pd.DataFrame,
) -> pd.DataFrame:
    """Computes composite Q4 Stress Score (0-100) and prescriptive action playbooks per zone_id."""
    df = activity_df.copy()
    df["month_num"] = df["year_month"].str.slice(5, 7).astype(int)
    hist = df[df["month_num"] <= 9]

    # Historical Q1-Q3 Net Flow ratio: (pickups - dropoffs) / max(pickups, 1)
    hist_zone = (
        hist.groupby("zone_id", as_index=False)
        .agg(
            q1q3_pickups=("pickup_trips", "sum"),
            q1q3_dropoffs=("dropoff_trips", "sum"),
            sum_wait=("sum_wait_minutes", "sum"),
            wait_valid=("wait_valid_trips", "sum"),
            sum_speed=("sum_speed_kmh", "sum"),
            speed_valid=("speed_valid_trips", "sum"),
        )
    )
    hist_zone["q1q3_avg_monthly_trips"] = hist_zone["q1q3_pickups"] / 9.0
    hist_zone["net_flow_ratio"] = np.where(
        hist_zone["q1q3_pickups"] > 0,
        (hist_zone["q1q3_pickups"] - hist_zone["q1q3_dropoffs"]) / hist_zone["q1q3_pickups"],
        0.0,
    )

    # Q4 aggregated forecast & revenue from zone_fleet_fc_df
    q4_fc = (
        zone_fleet_fc_df[zone_fleet_fc_df["month_num"] >= 10]
        .groupby("zone_id", as_index=False)
        .agg(
            q4_forecast_total_trips=("forecast_q4_only_p50", "sum"),
            q4_actual_total_trips=("actual_trips", "sum"),
            q4_forecast_p10_total=("forecast_q4_only_p10", "sum"),
            q4_forecast_p90_total=("forecast_q4_only_p90", "sum"),
            q4_predicted_revenue_usd=("predicted_revenue_usd", "sum"),
            q4_predicted_cbd_fee_usd=("predicted_cbd_fee_usd", "sum"),
            q1q3_equiv_total=("q1q3_equiv_trips", "sum"),
        )
    )

    # Peak shift capacity summed across fleets per (zone_id, day_type, time_bucket), then max over shifts
    shift_bucket = (
        shift_df.groupby(["zone_id", "day_type", "time_bucket"], as_index=False)
        .agg(
            bucket_q4_veh=("q4_active_vehicles_needed", "sum"),
            bucket_delta_veh=("additional_vehicles_needed", "sum"),
            bucket_trips=("q4_forecast_monthly_trips", "sum"),
            w_wait=("q4_predicted_wait_min", lambda s: 0.0),
        )
    )
    peak_veh = (
        shift_bucket.groupby("zone_id", as_index=False)
        .agg(
            q4_peak_vehicles_needed=("bucket_q4_veh", "max"),
            q4_peak_vehicles_delta=("bucket_delta_veh", "max"),
        )
    )
    # Also compute net daily shift delta on Weekday Evening Rush (peak demand window) for clearer reallocation
    rush_veh = (
        shift_bucket[
            (shift_bucket["day_type"] == "Weekday") & (shift_bucket["time_bucket"] == "04_Evening Rush (16-19)")
        ][["zone_id", "bucket_delta_veh"]]
        .rename(columns={"bucket_delta_veh": "evening_rush_delta_veh"})
    )

    # Weighted predicted speed & wait from shift_df
    shift_w = shift_df.copy()
    shift_w["wt_wait"] = shift_w["q4_predicted_wait_min"] * shift_w["q4_forecast_monthly_trips"]
    shift_w["wt_spd"] = shift_w["q4_predicted_speed_kmh"] * shift_w["q4_forecast_monthly_trips"]
    zone_sw = (
        shift_w.groupby("zone_id", as_index=False)
        .agg(
            wt_wait=("wt_wait", "sum"),
            wt_spd=("wt_spd", "sum"),
            tot_tr=("q4_forecast_monthly_trips", "sum"),
        )
    )
    zone_sw["q4_predicted_avg_wait_min"] = np.where(zone_sw["tot_tr"] > 0, zone_sw["wt_wait"] / zone_sw["tot_tr"], 4.8)
    zone_sw["q4_predicted_avg_speed_kmh"] = np.where(zone_sw["tot_tr"] > 0, zone_sw["wt_spd"] / zone_sw["tot_tr"], 21.0)

    z = dim_zone_df[["location_id", "borough", "zone_name", "has_geometry"]].rename(columns={"location_id": "zone_id"})
    risk = (
        z.merge(hist_zone[["zone_id", "q1q3_avg_monthly_trips", "net_flow_ratio"]], on="zone_id", how="left")
        .merge(q4_fc, on="zone_id", how="left")
        .merge(peak_veh, on="zone_id", how="left")
        .merge(rush_veh, on="zone_id", how="left")
        .merge(zone_sw[["zone_id", "q4_predicted_avg_wait_min", "q4_predicted_avg_speed_kmh"]], on="zone_id", how="left")
        .fillna(0.0)
    )

    risk["q4_lift_pct"] = np.where(
        risk["q1q3_equiv_total"] > 0,
        (risk["q4_forecast_total_trips"] - risk["q1q3_equiv_total"]) / risk["q1q3_equiv_total"],
        0.0,
    )
    risk["uncertainty_band_pct"] = np.where(
        risk["q4_forecast_total_trips"] > 0,
        (risk["q4_forecast_p90_total"] - risk["q4_forecast_p10_total"]) / (2.0 * risk["q4_forecast_total_trips"]),
        0.0,
    )
    risk["q4_predicted_net_flow"] = risk["q4_forecast_total_trips"] * risk["net_flow_ratio"]

    # Composite Stress Score (0-100) evaluated over active geographic zones
    geo_active = risk["has_geometry"] & (risk["q4_forecast_total_trips"] > 1000)

    def pct_rank(series: pd.Series) -> pd.Series:
        r = series.rank(pct=True)
        return np.where(geo_active, r, 0.0)

    lift_score = pct_rank(risk["q4_lift_pct"].clip(-0.2, 0.35))
    shortage_score = pct_rank(risk["q4_predicted_net_flow"].clip(lower=0.0))
    congestion_score = 0.5 * pct_rank(-risk["q4_predicted_avg_speed_kmh"]) + 0.5 * pct_rank(risk["q4_predicted_avg_wait_min"])
    unc_score = pct_rank(risk["uncertainty_band_pct"])

    raw_stress = 100.0 * (0.35 * lift_score + 0.25 * shortage_score + 0.25 * congestion_score + 0.15 * unc_score)
    risk["q4_stress_score"] = np.where(risk["has_geometry"], np.round(raw_stress, 1), 0.0)

    # Action playbooks
    actions = []
    rationales = []
    for row in risk.itertuples():
        if not row.has_geometry:
            actions.append("0. Non-Geographic / Outside NYC")
            rationales.append("Excluded from geographic dispatch zones (Unknown or Outside NYC).")
        elif row.q4_lift_pct < -0.01:
            actions.append("4. Q4 Contraction — Reallocate Surplus")
            rationales.append(
                f"Projected {row.q4_lift_pct*100:+.1f}% Q4 demand shift; redeploy {abs(row.evening_rush_delta_veh):.0f} surplus rush vehicles to high-surge zones."
            )
        elif row.q4_lift_pct >= 0.07 and (row.q4_predicted_net_flow > 5000 or row.q4_stress_score >= 68):
            actions.append("1. Critical Surge & Shortage")
            rationales.append(
                f"{row.q4_lift_pct*100:+.1f}% Q4 surge with +{row.q4_predicted_net_flow:,.0f} net pickup deficit; add +{max(1, row.q4_peak_vehicles_delta):.0f} peak vehicles & surge incentives."
            )
        elif row.q4_lift_pct >= 0.07:
            actions.append("2. High Surge — Peak Incentives")
            rationales.append(
                f"{row.q4_lift_pct*100:+.1f}% Q4 seasonal expansion; boost Evening Rush & Late Evening shift coverage (+{max(1, row.q4_peak_vehicles_delta):.0f} vehicles)."
            )
        elif row.q4_predicted_avg_speed_kmh < 16.5 or row.q4_predicted_avg_wait_min > 5.0:
            actions.append("3. Congestion Bottleneck")
            rationales.append(
                f"Slow {row.q4_predicted_avg_speed_kmh:.1f} km/h speed & {row.q4_predicted_avg_wait_min:.1f}m app wait; pre-stage standby drivers to prevent December queue buildup."
            )
        else:
            actions.append("5. Stable — Maintain Baseline")
            rationales.append(
                f"Moderate {row.q4_lift_pct*100:+.1f}% Q4 demand trajectory with balanced supply; maintain regular shift schedule."
            )

    risk["recommended_action"] = actions
    risk["action_rationale"] = rationales

    # Priority rank (1 = highest stress among geographic zones)
    risk["action_priority_rank"] = 0
    geo_idx = risk[risk["has_geometry"]].sort_values(["q4_stress_score", "q4_forecast_total_trips"], ascending=[False, False]).index
    risk.loc[geo_idx, "action_priority_rank"] = np.arange(1, len(geo_idx) + 1)

    out_cols = [
        "zone_id",
        "q1q3_avg_monthly_trips",
        "q4_forecast_total_trips",
        "q4_actual_total_trips",
        "q4_forecast_p10_total",
        "q4_forecast_p90_total",
        "q4_lift_pct",
        "uncertainty_band_pct",
        "q4_predicted_net_flow",
        "q4_predicted_avg_speed_kmh",
        "q4_predicted_avg_wait_min",
        "q4_predicted_revenue_usd",
        "q4_predicted_cbd_fee_usd",
        "q4_peak_vehicles_needed",
        "q4_peak_vehicles_delta",
        "q4_stress_score",
        "action_priority_rank",
        "recommended_action",
        "action_rationale",
    ]
    out = risk[out_cols].copy()
    for c in out_cols[1:-2]:
        if c in ("q4_lift_pct", "uncertainty_band_pct"):
            out[c] = out[c].round(4)
        elif c == "action_priority_rank":
            out[c] = out[c].astype(int)
        else:
            out[c] = out[c].round(2)
    return out.sort_values("zone_id").reset_index(drop=True)


def run_reconciliation_and_report(
    zone_fleet_fc_df: pd.DataFrame,
    val_df: pd.DataFrame,
    shift_df: pd.DataFrame,
    risk_df: pd.DataFrame,
    dim_zone_df: pd.DataFrame,
    meta: Dict[str, object],
    output_dir: Path,
) -> Dict[str, object]:
    """Verifies cross-table conservation and prints & saves the benchmark summary."""
    fc_q4_sum = float(zone_fleet_fc_df["forecast_q4_only_p50"].sum())
    risk_q4_sum = float(risk_df["q4_forecast_total_trips"].sum())
    shift_q4_sum = float(shift_df["q4_forecast_monthly_trips"].sum() * 3.0)
    val_champ_sum = float(
        val_df[
            (val_df["eval_split"] == "Out-of-Sample Holdout (Q4 Oct-Dec)")
            & (val_df["model_name"] == "Hybrid Ensemble (Champion)")
        ]["predicted_trips"].sum()
    )

    max_diff = max(abs(fc_q4_sum - risk_q4_sum), abs(fc_q4_sum - shift_q4_sum), abs(fc_q4_sum - val_champ_sum))
    rel_diff = max_diff / max(fc_q4_sum, 1.0)
    reconciled = rel_diff < 0.001

    holdout_metrics = meta["metrics_by_split"]["Out-of-Sample Holdout (Q4 Oct-Dec)"]
    champ_mae = holdout_metrics["Hybrid Ensemble (Champion)"]["mae"]
    naive_mae = holdout_metrics["Baseline: Last-Month Naive"]["mae"]
    ma3_mae = holdout_metrics["Baseline: 3-Month Moving Avg"]["mae"]
    red_vs_naive = (naive_mae - champ_mae) / naive_mae * 100.0
    red_vs_ma3 = (ma3_mae - champ_mae) / ma3_mae * 100.0

    # Top surge & contraction zones (min 150k Q4 trips)
    rz = risk_df.merge(
        dim_zone_df[["location_id", "borough", "zone_name", "has_geometry"]],
        left_on="zone_id",
        right_on="location_id",
        how="left",
    )
    geo_rz = rz[rz["has_geometry"] & (rz["q4_forecast_total_trips"] >= 150000)]
    top_surge = geo_rz.sort_values("q4_lift_pct", ascending=False).head(5)[
        ["zone_id", "borough", "zone_name", "q4_forecast_total_trips", "q4_lift_pct", "q4_stress_score", "recommended_action"]
    ]
    top_drop = geo_rz.sort_values("q4_lift_pct", ascending=True).head(3)[
        ["zone_id", "borough", "zone_name", "q4_forecast_total_trips", "q4_lift_pct", "q4_peak_vehicles_delta", "recommended_action"]
    ]

    print("\n" + "=" * 86)
    print("              Q4 DEMAND FORECAST & PRESCRIPTIVE OPS BENCHMARK REPORT              ")
    print("=" * 86)
    print(f"  Ensemble Blend (Tuned on Q3 CV Only) : {meta['champion_alpha_seasonal']:.2f} Seasonal + {meta['champion_beta_ridge']:.2f} Panel Ridge")
    print(f"  Cross-Table Q4 Forecast Sum (P50)    : {fc_q4_sum:,.0f} trips")
    print(f"  Reconciliation Check (Max Diff %)    : {rel_diff*100:.5f}% -> {'PASS' if reconciled else 'FAIL'}")

    for split_name, models in meta["metrics_by_split"].items():
        print(f"\n  [{split_name}] (263 Geographic NYC Zones)")
        print(f"  {'Model':<34s} | {'MAE':>9s} | {'WAPE':>7s} | {'RMSE':>10s} | {'Bias':>7s}")
        print("  " + "-" * 78)
        for m_name, _, _ in MODEL_CATALOG:
            m = models[m_name]
            print(f"  {m_name:<34s} | {m['mae']:9,.1f} | {m['wape_pct']:6.2f}% | {m['rmse']:10,.1f} | {m['bias_pct']:+6.2f}%")

    print(f"\n  Champion Error Reduction vs Naive    : -{red_vs_naive:.1f}% MAE")
    print(f"  Champion Error Reduction vs MA(3)    : -{red_vs_ma3:.1f}% MAE")
    print(f"  Q4 Holdout P80 Interval Coverage     : {holdout_metrics['Hybrid Ensemble (Champion)']['p80_coverage_pct']:.1f}%")
    print(f"  Projected Q4 Revenue / CBD Fee       : ${risk_df['q4_predicted_revenue_usd'].sum()/1e9:.3f}B / ${risk_df['q4_predicted_cbd_fee_usd'].sum()/1e6:.2f}M")

    print("\n  Top 5 High-Volume Q4 Surge Zones (>=150k Q4 trips):")
    for r in top_surge.itertuples():
        print(f"    - {r.zone_name} ({r.borough}): {r.q4_forecast_total_trips:,.0f} trips | {r.q4_lift_pct*100:+.1f}% lift | Stress {r.q4_stress_score} | {r.recommended_action}")

    print("\n  Top 3 Contraction / Surplus Reallocation Zones:")
    for r in top_drop.itertuples():
        print(f"    - {r.zone_name} ({r.borough}): {r.q4_forecast_total_trips:,.0f} trips | {r.q4_lift_pct*100:+.1f}% lift | Peak Veh Delta {r.q4_peak_vehicles_delta:+.1f} | {r.recommended_action}")
    print("=" * 86 + "\n")

    if not reconciled:
        raise AssertionError(f"Forecast reconciliation failed: rel_diff={rel_diff:.6f}")

    summary_payload = {
        "ensemble_weights": {
            "non_summer_day_type_seasonal": meta["champion_alpha_seasonal"],
            "panel_ridge_ml": meta["champion_beta_ridge"],
        },
        "reconciliation": {
            "zone_fleet_q4_sum": fc_q4_sum,
            "risk_q4_sum": risk_q4_sum,
            "shift_q4_sum": shift_q4_sum,
            "validation_champ_sum": val_champ_sum,
            "max_rel_diff_pct": rel_diff * 100.0,
            "passed": reconciled,
        },
        "metrics_by_split": meta["metrics_by_split"],
        "error_reduction_pct": {
            "vs_last_month_naive": red_vs_naive,
            "vs_3_month_moving_avg": red_vs_ma3,
        },
        "q4_totals": {
            "forecast_p50_trips": fc_q4_sum,
            "actual_q4_trips": float(risk_df["q4_actual_total_trips"].sum()),
            "predicted_revenue_usd": float(risk_df["q4_predicted_revenue_usd"].sum()),
            "predicted_cbd_fee_usd": float(risk_df["q4_predicted_cbd_fee_usd"].sum()),
        },
    }
    summary_path = output_dir / "q4_forecast_summary.json"
    summary_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    return summary_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Q4 Demand Forecast & Prescriptive Operations Gold Marts")
    parser.add_argument("--gold-dir", type=Path, default=POWERBI_GOLD_DIR, help="Path to data/gold/powerbi directory")
    args = parser.parse_args()

    gold_dir: Path = args.gold_dir
    logger.info(f"Loading Gold Star Schema inputs from {gold_dir}")
    activity_df, dim_zone_df, _, dim_fleet_df = load_gold_inputs(gold_dir)
    cal_df = get_2025_calendar_table()

    logger.info("Building Zone x Month panel and running Walk-Forward Q3 CV + Blind Q4 Forecast...")
    panel = build_zone_month_panel(activity_df, dim_zone_df, cal_df)
    val_df, zone_q4_df, meta = run_walk_forward_cv_and_q4_forecast(panel, cal_df)

    logger.info("Disaggregating forecasts by Fleet and Shift (Day Type x Time Bucket)...")
    zone_fleet_fc_df = build_zone_fleet_forecast_mart(activity_df, zone_q4_df, dim_zone_df, dim_fleet_df)
    shift_df = build_shift_capacity_mart(activity_df, zone_fleet_fc_df, cal_df)
    risk_df = build_zone_risk_action_mart(activity_df, zone_fleet_fc_df, shift_df, dim_zone_df)

    outputs = {
        "gold_q4_zone_forecast.parquet": zone_fleet_fc_df,
        "gold_q4_model_validation.parquet": val_df,
        "gold_q4_shift_capacity.parquet": shift_df,
        "gold_q4_zone_risk_action.parquet": risk_df,
    }
    for fname, df_out in outputs.items():
        target = gold_dir / fname
        df_out.to_parquet(target, index=False, compression="snappy")
        size_mb = target.stat().st_size / (1024 * 1024)
        logger.info(f"Wrote {target} ({len(df_out):,} rows, {size_mb:.2f} MB)")

    run_reconciliation_and_report(zone_fleet_fc_df, val_df, shift_df, risk_df, dim_zone_df, meta, gold_dir)


if __name__ == "__main__":
    main()
