"""Inventory registration, demand forecasting, stockout opportunity cost, and overstock analytics."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import math
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import domain
from app.models.optimization import OptimizationMarketSale, OptimizationProductPlan, OptimizationRun
from app.services.datasets import get_active_dataset
from app.services.inventory import InvalidOptimizationRunError, NoSuccessfulOptimizationError, ZERO


METHOD_LABELS = {
    "holt": "Suavizamiento Exponencial Doble (Holt)",
    "ses": "Suavizamiento Exponencial Simple (SES)",
    "sma": "Media Móvil Simple (SMA)",
    "expected_scenarios": "Demanda Esperada Ponderada (Escenarios)",
}


def _r(val: float | Decimal, digits: int = 2) -> float:
    return round(float(val), digits)


def _error_metrics(actual: list[float], predicted: list[float]) -> dict[str, float]:
    # Evaluate on t >= 1 so t=0 initialization doesn't artificially skew errors.
    pairs = [(a, p) for a, p in zip(actual[1:], predicted[1:])]
    if not pairs:
        pairs = list(zip(actual, predicted))
    n = len(pairs)
    if n == 0:
        return {"mae": 0.0, "rmse": 0.0, "mape_pct": 0.0, "bias": 0.0}
    abs_errs = [abs(a - p) for a, p in pairs]
    sq_errs = [(a - p) ** 2 for a, p in pairs]
    signed_errs = [a - p for a, p in pairs]
    pct_errs = [abs(a - p) / a * 100.0 for a, p in pairs if a > 1e-6]
    return {
        "mae": _r(sum(abs_errs) / n),
        "rmse": _r(math.sqrt(sum(sq_errs) / n)),
        "mape_pct": _r(sum(pct_errs) / len(pct_errs)) if pct_errs else 0.0,
        "bias": _r(sum(signed_errs) / n),
    }


def _forecast_series(
    y: list[float],
    expected_y: list[float],
    *,
    alpha: float,
    beta: float,
    sma_window: int,
    horizon: int,
) -> dict[str, dict[str, Any]]:
    n = len(y)
    if n == 0:
        empty = {"fitted": [], "future": [], "metrics": {"mae": 0.0, "rmse": 0.0, "mape_pct": 0.0, "bias": 0.0}}
        return {k: dict(empty) for k in METHOD_LABELS}

    # 1. SMA
    w = max(1, min(sma_window, n))
    sma_fit = [y[0]]
    for t in range(1, n):
        window_vals = y[max(0, t - w):t]
        sma_fit.append(sum(window_vals) / len(window_vals))
    sma_hist = list(y)
    sma_future = []
    for _ in range(horizon):
        nxt = sum(sma_hist[-w:]) / min(w, len(sma_hist))
        sma_future.append(max(0.0, nxt))
        sma_hist.append(nxt)

    # 2. SES
    ses_fit = [y[0]]
    level = y[0]
    for t in range(1, n):
        ses_fit.append(max(0.0, level))
        level = alpha * y[t] + (1.0 - alpha) * level
    ses_future = [max(0.0, level) for _ in range(horizon)]

    # 3. Holt Double Exponential Smoothing
    holt_fit = [y[0]]
    h_level = y[0]
    h_trend = (y[1] - y[0]) if n > 1 else 0.0
    for t in range(1, n):
        pred = max(0.0, h_level + h_trend)
        holt_fit.append(pred)
        new_level = alpha * y[t] + (1.0 - alpha) * (h_level + h_trend)
        new_trend = beta * (new_level - h_level) + (1.0 - beta) * h_trend
        h_level, h_trend = new_level, new_trend
    holt_future = [max(0.0, h_level + h * h_trend) for h in range(1, horizon + 1)]

    # 4. Cross-scenario expected demand
    exp_fit = list(expected_y) if len(expected_y) == n else list(y)
    tail_avg = sum(exp_fit[-min(3, len(exp_fit)):]) / min(3, len(exp_fit))
    exp_future = [max(0.0, tail_avg) for _ in range(horizon)]

    return {
        "holt": {"fitted": holt_fit, "future": holt_future, "metrics": _error_metrics(y, holt_fit)},
        "ses": {"fitted": ses_fit, "future": ses_future, "metrics": _error_metrics(y, ses_fit)},
        "sma": {"fitted": sma_fit, "future": sma_future, "metrics": _error_metrics(y, sma_fit)},
        "expected_scenarios": {"fitted": exp_fit, "future": exp_future, "metrics": _error_metrics(y, exp_fit)},
    }


def build_inventory_analytics(
    db: Session,
    *,
    run_id: UUID | None = None,
    method: str = "holt",
    alpha: float = 0.35,
    beta: float = 0.20,
    sma_window: int = 3,
    forecast_horizon: int = 3,
    overstock_coverage_ratio: float = 1.5,
) -> dict[str, Any]:
    if method not in METHOD_LABELS:
        method = "holt"

    dataset, dataset_import = get_active_dataset(db)
    successful_runs = list(db.scalars(
        select(OptimizationRun)
        .where(OptimizationRun.dataset_id == dataset.id, OptimizationRun.status == "succeeded")
        .order_by(OptimizationRun.created_at.desc())
        .limit(25)
    ))
    if not successful_runs:
        raise NoSuccessfulOptimizationError("No hay una optimización exitosa para analizar inventarios.")

    if run_id is None:
        selected_run = successful_runs[0]
    else:
        selected_run = next((r for r in successful_runs if r.id == run_id), None)
        if selected_run is None:
            raise InvalidOptimizationRunError("La ejecución solicitada no existe, no terminó o no pertenece al dataset activo.")

    plan_rows = list(db.scalars(
        select(OptimizationProductPlan)
        .where(OptimizationProductPlan.run_id == selected_run.id)
        .order_by(OptimizationProductPlan.period, OptimizationProductPlan.product_code)
    ))
    market_rows = list(db.scalars(
        select(OptimizationMarketSale)
        .where(OptimizationMarketSale.run_id == selected_run.id)
        .order_by(OptimizationMarketSale.period, OptimizationMarketSale.product_code, OptimizationMarketSale.market_code)
    ))
    lot_cost_rows = db.execute(
        select(
            domain.product_lot_costs.c.product_code,
            domain.product_lot_costs.c.cost,
            domain.product_lot_costs.c.initial_end_stock,
        )
        .where(domain.product_lot_costs.c.dataset_id == dataset.id)
        .order_by(domain.product_lot_costs.c.product_code)
    ).all()
    product_costs = {r.product_code: r.cost for r in lot_cost_rows}
    initial_stock = {r.product_code: r.initial_end_stock for r in lot_cost_rows}
    holding_cost_rate = db.scalar(
        select(domain.holding_costs.c.holding_cost).where(domain.holding_costs.c.dataset_id == dataset.id)
    ) or ZERO

    scenarios_rows = db.execute(
        select(domain.scenarios.c.scenario, domain.scenarios.c.normalized_probability)
        .where(domain.scenarios.c.dataset_id == dataset.id)
    ).all()
    prob_sum = sum(float(r.normalized_probability) for r in scenarios_rows)
    scen_probs = {
        int(r.scenario): (float(r.normalized_probability) / prob_sum if prob_sum > 0 else 1.0 / len(scenarios_rows))
        for r in scenarios_rows
    }

    cd_all = db.execute(
        select(domain.contract_demands.c.product_code, domain.contract_demands.c.period, domain.contract_demands.c.scenario, domain.contract_demands.c.demand)
        .where(domain.contract_demands.c.dataset_id == dataset.id)
    ).all()
    ncd_all = db.execute(
        select(domain.non_contract_demands.c.product_code, domain.non_contract_demands.c.period, domain.non_contract_demands.c.scenario, domain.non_contract_demands.c.demand)
        .where(domain.non_contract_demands.c.dataset_id == dataset.id)
    ).all()
    cf_rows = db.execute(
        select(domain.contract_forecasts.c.product_code, domain.contract_forecasts.c.period, domain.contract_forecasts.c.forecast)
        .where(domain.contract_forecasts.c.dataset_id == dataset.id)
    ).all()

    products = sorted({r.product_code for r in plan_rows} | set(product_costs))
    periods = sorted({r.period for r in plan_rows})

    # Realized total demand in selected scenario & cross-scenario expected demand
    scen_dem_pp: dict[tuple[str, int], float] = defaultdict(float)
    exp_dem_pp: dict[tuple[str, int], float] = defaultdict(float)
    contract_scen_pp: dict[tuple[str, int], float] = defaultdict(float)
    for r in cd_all:
        val = float(r.demand)
        exp_dem_pp[(r.product_code, r.period)] += scen_probs.get(r.scenario, 0.0) * val
        if r.scenario == selected_run.scenario:
            scen_dem_pp[(r.product_code, r.period)] += val
            contract_scen_pp[(r.product_code, r.period)] += val
    for r in ncd_all:
        val = float(r.demand)
        exp_dem_pp[(r.product_code, r.period)] += scen_probs.get(r.scenario, 0.0) * val
        if r.scenario == selected_run.scenario:
            scen_dem_pp[(r.product_code, r.period)] += val

    # Contract forecast accuracy
    cf_pp: dict[tuple[str, int], float] = defaultdict(float)
    for r in cf_rows:
        cf_pp[(r.product_code, r.period)] += float(r.forecast)
    cf_actuals = [contract_scen_pp[(p, t)] for p in products for t in periods]
    cf_preds = [cf_pp[(p, t)] for p in products for t in periods]
    cf_metrics = _error_metrics([0.0, *cf_actuals], [0.0, *cf_preds])

    # Aggregate Forecast
    agg_actual = [sum(scen_dem_pp[(p, t)] for p in products) for t in periods]
    agg_expected = [sum(exp_dem_pp[(p, t)] for p in products) for t in periods]
    agg_models = _forecast_series(agg_actual, agg_expected, alpha=alpha, beta=beta, sma_window=sma_window, horizon=forecast_horizon)
    ts_candidates = ("holt", "ses", "sma")
    recommended_method = min(ts_candidates, key=lambda m: agg_models[m]["metrics"]["rmse"])
    rec_rmse = agg_models[recommended_method]["metrics"]["rmse"]
    rec_mape = agg_models[recommended_method]["metrics"]["mape_pct"]

    rationale_map = {
        "holt": f"Holt (Suavizamiento Doble) logra el menor RMSE ({rec_rmse:,.2f}) y MAPE ({rec_mape:.2f}%) al capturar nivel y tendencia mensual de la demanda de cables.",
        "ses": f"SES logra el menor RMSE ({rec_rmse:,.2f}) y MAPE ({rec_mape:.2f}%), ideal cuando la demanda oscila alrededor de un nivel estable sin tendencia marcada.",
        "sma": f"Media Móvil Simple (SMA-{sma_window}) logra el menor RMSE ({rec_rmse:,.2f}) y MAPE ({rec_mape:.2f}%), suavizando picos puntuales entre períodos.",
    }

    model_comparison = [
        {
            "method": m_key,
            "label": METHOD_LABELS[m_key],
            **agg_models[m_key]["metrics"],
            "next_period_forecast": _r(agg_models[m_key]["future"][0]) if agg_models[m_key]["future"] else 0.0,
            "is_recommended": m_key == recommended_method,
        }
        for m_key in ("holt", "ses", "sma", "expected_scenarios")
    ]

    chosen_agg = agg_models[method]
    chosen_rmse = max(1.0, chosen_agg["metrics"]["rmse"])
    aggregate_series: list[dict[str, Any]] = []
    for idx, t in enumerate(periods):
        act = agg_actual[idx]
        pred = chosen_agg["fitted"][idx]
        aggregate_series.append({
            "period": t,
            "label": f"P{t}",
            "actual": _r(act),
            "forecast": _r(pred),
            "expected_scenarios": _r(agg_expected[idx]),
            "lower_90": None,
            "upper_90": None,
            "is_future": False,
            "error": _r(act - pred),
        })
    last_period = periods[-1] if periods else 12
    for h_idx, f_val in enumerate(chosen_agg["future"], start=1):
        margin_band = 1.645 * chosen_rmse * math.sqrt(h_idx)
        aggregate_series.append({
            "period": last_period + h_idx,
            "label": f"P{last_period + h_idx} (Proy.)",
            "actual": None,
            "forecast": _r(f_val),
            "expected_scenarios": _r(agg_models["expected_scenarios"]["future"][h_idx - 1]),
            "lower_90": _r(max(0.0, f_val - margin_band)),
            "upper_90": _r(f_val + margin_band),
            "is_future": True,
            "error": None,
        })

    # Per-product forecast
    product_forecasts: list[dict[str, Any]] = []
    for p in products:
        y_p = [scen_dem_pp[(p, t)] for t in periods]
        exp_p = [exp_dem_pp[(p, t)] for t in periods]
        p_models = _forecast_series(y_p, exp_p, alpha=alpha, beta=beta, sma_window=sma_window, horizon=forecast_horizon)
        p_chosen = p_models[method]
        half = max(1, len(y_p) // 2)
        first_avg = sum(y_p[:half]) / half
        second_avg = sum(y_p[half:]) / max(1, len(y_p) - half)
        rel_diff = (second_avg - first_avg) / max(1.0, first_avg)
        trend_dir = "creciente" if rel_diff > 0.05 else ("decreciente" if rel_diff < -0.05 else "estable")
        p_series = [
            {"period": periods[i], "label": f"P{periods[i]}", "actual": _r(y_p[i]), "forecast": _r(p_chosen["fitted"][i]), "is_future": False}
            for i in range(len(periods))
        ] + [
            {"period": last_period + h + 1, "label": f"P{last_period + h + 1}", "actual": None, "forecast": _r(val), "is_future": True}
            for h, val in enumerate(p_chosen["future"])
        ]
        product_forecasts.append({
            "product_code": p,
            "total_demand": _r(sum(y_p)),
            "avg_period_demand": _r(sum(y_p) / max(1, len(y_p))),
            "mae": p_chosen["metrics"]["mae"],
            "rmse": p_chosen["metrics"]["rmse"],
            "mape_pct": p_chosen["metrics"]["mape_pct"],
            "next_period_forecast": _r(p_chosen["future"][0]) if p_chosen["future"] else 0.0,
            "horizon_total_forecast": _r(sum(p_chosen["future"])),
            "trend_direction": trend_dir,
            "series": p_series,
        })

    # Stockout & Opportunity Cost
    total_opt_demand = 0.0
    total_accepted = 0.0
    total_unmet = 0.0
    profitable_unmet = 0.0
    unprofitable_rejected = 0.0
    lost_revenue = 0.0
    total_opp_cost = 0.0
    stockout_events = 0

    so_by_product: dict[str, dict[str, float]] = defaultdict(lambda: {"unmet_units": 0.0, "profitable_unmet_units": 0.0, "lost_revenue": 0.0, "opportunity_cost": 0.0})
    so_by_period: dict[int, dict[str, float]] = defaultdict(lambda: {"unmet_units": 0.0, "opportunity_cost": 0.0})
    stockout_details: list[dict[str, Any]] = []

    for ms in market_rows:
        avail_d = float(ms.available_demand)
        acc = float(ms.accepted_sales)
        price = float(ms.unit_price)
        unit_cost = float(product_costs.get(ms.product_code, ZERO))
        unmet = max(0.0, avail_d - acc)
        total_opt_demand += avail_d
        total_accepted += acc
        if unmet > 1e-4:
            unit_margin = price - unit_cost
            opp = unmet * max(0.0, unit_margin)
            rev_loss = unmet * price
            total_unmet += unmet
            lost_revenue += rev_loss
            total_opp_cost += opp
            if unit_margin > 0:
                profitable_unmet += unmet
                stockout_events += 1
            else:
                unprofitable_rejected += unmet
            so_by_product[ms.product_code]["unmet_units"] += unmet
            so_by_product[ms.product_code]["profitable_unmet_units"] += unmet if unit_margin > 0 else 0.0
            so_by_product[ms.product_code]["lost_revenue"] += rev_loss
            so_by_product[ms.product_code]["opportunity_cost"] += opp
            so_by_period[ms.period]["unmet_units"] += unmet
            so_by_period[ms.period]["opportunity_cost"] += opp
            stockout_details.append({
                "product_code": ms.product_code,
                "market_code": ms.market_code,
                "period": ms.period,
                "available_demand": _r(avail_d),
                "accepted_sales": _r(acc),
                "unmet_demand": _r(unmet),
                "unit_price": _r(price, 4),
                "unit_cost": _r(unit_cost, 4),
                "unit_margin": _r(unit_margin, 4),
                "lost_revenue": _r(rev_loss),
                "opportunity_cost": _r(opp),
                "reason": "Restricción de capacidad / lote" if unit_margin > 0 else "Margen unitario negativo (rechazo económico)",
            })
    stockout_details.sort(key=lambda r: (-r["opportunity_cost"], -r["unmet_demand"]))

    # Overstock Analysis
    next_period_map = {periods[i]: periods[i + 1] if i + 1 < len(periods) else None for i in range(len(periods))}
    hc_rate = float(holding_cost_rate)
    zero_stock_risk_periods = 0
    total_overstock_units = 0.0
    total_immobilized_capital = 0.0
    total_excess_holding = 0.0

    ov_by_product: dict[str, dict[str, Any]] = defaultdict(lambda: {"inv_sum": 0.0, "outflow_sum": 0.0, "overstock_units": 0.0, "immobilized_capital": 0.0, "excess_holding_cost": 0.0, "overstock_periods": 0, "periods_count": 0})
    ov_by_period: dict[int, dict[str, float]] = defaultdict(lambda: {"ending_inventory": 0.0, "overstock_units": 0.0, "immobilized_capital": 0.0, "excess_holding_cost": 0.0})
    overstock_rows: list[dict[str, Any]] = []

    for row in plan_rows:
        inv_end = float(row.ending_inventory)
        outflow = float(row.contract_demand) + float(row.non_contract_sales)
        cur_demand = scen_dem_pp[(row.product_code, row.period)]
        if inv_end <= 1e-4 and cur_demand > 1e-4:
            zero_stock_risk_periods += 1

        nxt = next_period_map.get(row.period)
        nxt_demand = scen_dem_pp[(row.product_code, nxt)] if nxt is not None else 0.0
        ceiling = overstock_coverage_ratio * nxt_demand
        over_u = max(0.0, inv_end - ceiling)
        unit_cost = float(product_costs.get(row.product_code, ZERO))
        immob_cap = over_u * unit_cost
        ex_hold = over_u * hc_rate
        coverage = (inv_end / nxt_demand) if nxt_demand > 1e-6 else (99.0 if inv_end > 1e-4 else 0.0)

        total_overstock_units += over_u
        total_immobilized_capital += immob_cap
        total_excess_holding += ex_hold

        ov_p = ov_by_product[row.product_code]
        ov_p["inv_sum"] += inv_end
        ov_p["outflow_sum"] += outflow
        ov_p["overstock_units"] += over_u
        ov_p["immobilized_capital"] += immob_cap
        ov_p["excess_holding_cost"] += ex_hold
        ov_p["periods_count"] += 1
        if over_u > 1e-4:
            ov_p["overstock_periods"] += 1

        ov_t = ov_by_period[row.period]
        ov_t["ending_inventory"] += inv_end
        ov_t["overstock_units"] += over_u
        ov_t["immobilized_capital"] += immob_cap
        ov_t["excess_holding_cost"] += ex_hold

        if over_u > 1e-4 or inv_end > 1e-4:
            overstock_rows.append({
                "product_code": row.product_code,
                "period": row.period,
                "ending_inventory": _r(inv_end),
                "next_period_demand": _r(nxt_demand),
                "target_ceiling": _r(ceiling),
                "overstock_units": _r(over_u),
                "coverage_periods": _r(min(coverage, 99.0)),
                "immobilized_capital": _r(immob_cap),
                "excess_holding_cost": _r(ex_hold),
                "status": "Sobreinventario" if over_u > 1e-4 else "Stock saludable",
            })

    overstock_by_product = []
    product_comparison = []
    for p in products:
        ov_p = ov_by_product[p]
        avg_inv = ov_p["inv_sum"] / max(1, ov_p["periods_count"])
        turnover = (ov_p["outflow_sum"] / avg_inv) if avg_inv > 1e-4 else None
        overstock_by_product.append({
            "product_code": p,
            "avg_inventory": _r(avg_inv),
            "total_outflow": _r(ov_p["outflow_sum"]),
            "turnover_ratio": _r(turnover) if turnover is not None else None,
            "overstock_units": _r(ov_p["overstock_units"]),
            "overstock_periods": ov_p["overstock_periods"],
            "immobilized_capital": _r(ov_p["immobilized_capital"]),
            "excess_holding_cost": _r(ov_p["excess_holding_cost"]),
        })
        product_comparison.append({
            "product_code": p,
            "stockout_opportunity_cost": _r(so_by_product[p]["opportunity_cost"]),
            "stockout_unmet_units": _r(so_by_product[p]["unmet_units"]),
            "overstock_immobilized_capital": _r(ov_p["immobilized_capital"]),
            "overstock_holding_cost": _r(ov_p["excess_holding_cost"]),
            "overstock_units": _r(ov_p["overstock_units"]),
        })

    return {
        "dataset": {
            "id": str(dataset.id),
            "original_filename": dataset_import.original_filename,
            "version": dataset.version,
        },
        "selected_run": {
            "id": str(selected_run.id),
            "scenario": selected_run.scenario,
            "contract_code": selected_run.contract_code,
            "flexibility": float(selected_run.flexibility),
        },
        "inventory_registration": {
            "registered": True,
            "source_table": "Operations / Prod_Lot_Cost_Stock (initial_end_stock)",
            "balance_equation": "I[p, t] = I[p, t-1] + x[p, t] - d_C[p, t] - sum_n q[p, n, t]",
            "holding_cost_rate": hc_rate,
            "initial_stock_by_product": {p: float(initial_stock.get(p, ZERO)) for p in products},
            "explanation": (
                "Sí se registra inventario: el Excel aporta el inventario inicial por producto (initial_end_stock) "
                "y el optimizador controla el balance mensual de entradas, salidas, remanente y costo de almacenamiento."
            ),
        },
        "forecast": {
            "selected_method": method,
            "selected_method_label": METHOD_LABELS[method],
            "recommended_method": recommended_method,
            "recommended_method_label": METHOD_LABELS[recommended_method],
            "recommended_rationale": rationale_map[recommended_method],
            "parameters": {"alpha": alpha, "beta": beta, "sma_window": sma_window, "forecast_horizon": forecast_horizon},
            "model_comparison": model_comparison,
            "aggregate_series": aggregate_series,
            "product_forecasts": product_forecasts,
            "contract_forecast_accuracy": cf_metrics,
        },
        "stockout": {
            "summary": {
                "total_optional_demand": _r(total_opt_demand),
                "total_accepted_sales": _r(total_accepted),
                "total_unmet_units": _r(total_unmet),
                "profitable_unmet_units": _r(profitable_unmet),
                "unprofitable_rejected_units": _r(unprofitable_rejected),
                "lost_revenue_usd": _r(lost_revenue),
                "total_opportunity_cost_usd": _r(total_opp_cost),
                "service_rate_pct": _r(total_accepted / total_opt_demand * 100.0 if total_opt_demand > 0 else 0.0),
                "stockout_events_count": stockout_events,
                "zero_stock_risk_periods": zero_stock_risk_periods,
            },
            "by_period": [
                {"period": t, "unmet_units": _r(so_by_period[t]["unmet_units"]), "opportunity_cost": _r(so_by_period[t]["opportunity_cost"])}
                for t in periods
            ],
            "details": stockout_details[:60],
        },
        "overstock": {
            "coverage_ratio": overstock_coverage_ratio,
            "summary": {
                "total_overstock_units": _r(total_overstock_units),
                "immobilized_capital_usd": _r(total_immobilized_capital),
                "excess_holding_cost_usd": _r(total_excess_holding),
                "total_overstock_impact_usd": _r(total_immobilized_capital + total_excess_holding),
                "overstock_product_periods": sum(1 for r in overstock_rows if r["overstock_units"] > 0),
            },
            "by_product": overstock_by_product,
            "by_period": [
                {
                    "period": t,
                    "ending_inventory": _r(ov_by_period[t]["ending_inventory"]),
                    "overstock_units": _r(ov_by_period[t]["overstock_units"]),
                    "immobilized_capital": _r(ov_by_period[t]["immobilized_capital"]),
                    "excess_holding_cost": _r(ov_by_period[t]["excess_holding_cost"]),
                }
                for t in periods
            ],
            "details": sorted(overstock_rows, key=lambda r: (-r["overstock_units"], r["period"], r["product_code"]))[:60],
        },
        "product_comparison": product_comparison,
    }
