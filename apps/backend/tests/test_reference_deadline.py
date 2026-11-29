"""Deadline accounting must never turn scheduled or unfinished meters into sales."""
from decimal import Decimal as D

import pytest

from app.services.scenario_solver import build_independent_reference_plan
from app.services.production_scheduling import ProductionSchedulingError


def data(periods=(1,)):
    return {
        "products": ["A"], "machines": ["M"], "periods": list(periods),
        "non_contract": {("A", "N", t): {"demand": D(10), "price": D(5)} for t in periods},
        "operation_times": {("A", "M"): D(1)},
        "capacities": {("M", t): (D(20), D(0)) for t in periods},
        "product_data": {"A": {"cost": D(1), "minimum_lot": D(0), "initial_stock": D(0)}},
        "machine_costs": {"M": (D("0.1"), D(0))}, "holding_cost": D("0.1"),
        "contract_demand": {("A", t): D(5) for t in periods},
        "contract_revenue": {("A", t): D(20) for t in periods},
    }


def evaluator(completed=3, in_window=False):
    def run(inputs, production, *args, **kwargs):
        t, amounts = next(iter(production.items()))
        planned = amounts["A"]
        return [{"period": t, "horizon": 20, "completion": 25 if not in_window else 19,
                 "completedWithinHorizon": in_window, "completedByProduct": {"A": completed},
                 "releasedByProduct": {"A": planned}, "workInProcessByProduct": {"A": planned - completed},
                 "lateByProduct": {"A": planned - completed}, "finishedWithinHorizon": completed,
                 "usage": {"M": {"regular": planned, "overtime": 0}},
                 "setupCost": 0, "repairCost": 0}]
    return run


def test_late_production_never_generates_current_sales_or_next_month_stock(monkeypatch):
    monkeypatch.setattr("app.services.production_scheduling.evaluate_schedules", evaluator())
    result = build_independent_reference_plan(data((1, 2)), validate_schedule=True, scheduling_inputs={})
    assert result["contract_revenue"] == 24  # 3 delivered * $4, in each period
    assert result["non_contract_revenue"] == 0
    assert result["contract_shortage_units"] == 4
    assert result["monthly_plans"][0]["work_in_process"] == {"A": 12}
    assert result["monthly_plans"][0]["late_production"] == {"A": 12}
    assert result["monthly_plans"][0]["ending_inventory"] == 0
    assert result["monthly_plans"][1]["planned_production"] == {"A": 15}
    assert result["comparable_at_full_contract_service"] is False
    assert result["validation_checks"]["within_window"] is False


def test_optional_minimum_is_checked_on_deliverable_sales(monkeypatch):
    monkeypatch.setattr("app.services.production_scheduling.evaluate_schedules", evaluator(5, True))
    result = build_independent_reference_plan(data(), validate_schedule=True, scheduling_inputs={}, min_optional_service_pct=50)
    assert result["contracts_fulfilled"]
    assert result["validation_checks"]["optional_service_required_m"] == 5
    assert not result["validation_checks"]["optional_service_satisfied"]
    assert not result["comparable_at_full_contract_service"]


def test_scheduler_failure_is_fail_closed(monkeypatch):
    def fail(*args, **kwargs):
        raise ProductionSchedulingError("unavailable")
    monkeypatch.setattr("app.services.production_scheduling.evaluate_schedules", fail)
    result = build_independent_reference_plan(data(), validate_schedule=True, scheduling_inputs={})
    assert not result["des_evaluated"]
    assert not result["comparable_at_full_contract_service"]
    assert result["total_revenue"] == 0
    assert result["execution_errors"]


def test_complete_schedule_reconciles_revenue_costs_and_is_comparable(monkeypatch):
    monkeypatch.setattr("app.services.production_scheduling.evaluate_schedules", evaluator(15, True))
    result = build_independent_reference_plan(data(), validate_schedule=True, scheduling_inputs={}, min_optional_service_pct=100)
    assert result["comparable_at_full_contract_service"]
    assert result["total_revenue"] == 70
    assert result["margin"] == pytest.approx(70 - 15 - 1.5)
    assert result["monthly_plans"][0]["period_margin"] == result["margin"]


def test_contract_only_reference_does_not_sell_optional_meters():
    result = build_independent_reference_plan(data(), allow_optional_sales=False)
    assert result["non_contract_sales"] == 0
    assert result["total_production"] == 5


def test_comparison_never_claims_same_evaluator_when_des_failed(monkeypatch):
    from test_production_optimization import make_session, seed_optimization_dataset
    from app.services.production_optimization import create_optimization_run, execute_optimization_run
    from app.services.production_scheduling import compute_engine_fingerprint
    from app.services.before_after import build_before_after_comparison

    with make_session() as db:
        seed_optimization_dataset(db)
        run = execute_optimization_run(db, create_optimization_run(db, scenario=1, contract_code="QF", flexibility=D("0.1")).id)
        snapshot = dict(run.input_snapshot)
        snapshot.update(optimization_mode="integrated", engine_fingerprint=compute_engine_fingerprint(),
                        scheduling_inputs={}, production_schedule=[{"period": t, "horizon": 120, "completion": 110} for t in (1, 2)])
        run.input_snapshot = snapshot
        run.result_summary = {**run.result_summary, "optimization_mode": "integrated"}
        db.commit()

        def fail(*args, **kwargs):
            raise ProductionSchedulingError("unavailable")
        monkeypatch.setattr("app.services.production_scheduling.evaluate_schedules", fail)
        result = build_before_after_comparison(db, run.id, present_changeover_time=D(0), present_setup_cost=D(0))
        comparison = result["principal_comparison"]
        assert comparison["comparability"]["same_evaluator"] is False
        assert comparison["comparability"]["comparable_at_full_contract_service"] is False
        assert comparison["before_reference"]["execution_errors"]
