from pyomo.environ import Suffix, TransformationFactory, value
from pyomo.contrib.solver.common.util import NoDualsError, NoReducedCostsError

from app.services.solver_diagnostics import OptimizationSolveError, solve_with_diagnostics


def analyze_relaxation(model, *, integrated: bool) -> dict:
    """Evaluate the exact monthly model with fractional activations and fixed input coefficients."""
    lp = model.clone()
    TransformationFactory("core.relax_integer_vars").apply_to(lp)
    lp.dual = Suffix(direction=Suffix.IMPORT)
    lp.rc = Suffix(direction=Suffix.IMPORT)
    try:
        certificate = solve_with_diagnostics(lp, label="la relajación lineal", time_limit=10, relative_gap=0)
    except (NoDualsError, NoReducedCostsError) as error:
        raise OptimizationSolveError("HiGHS no devolvió duales o costos reducidos para este LP.") from error
    if not certificate["optimal_within_tolerance"]:
        raise OptimizationSolveError("La relajación lineal no tiene un óptimo certificado.")

    capacities = []
    components = [("regular", lp.regular_capacity), ("extra", lp.overtime_capacity)]
    if integrated:
        components.append(("ventana", lp.window_load))
    for name, component in components:
        for (machine, period), constraint in component.items():
            capacities.append({
                "machine_code": machine, "period": period, "capacity_type": name,
                "slack_seconds": max(0.0, value(constraint.upper) - value(constraint.body)),
                "shadow_price_usd_per_second": lp.dual.get(constraint),
            })
    reduced_costs = []
    for (product, period), variable in lp.production.items():
        reduced_costs.append({"product_code": product, "period": period, "market_code": None,
                              "reduced_cost_usd_per_meter": lp.rc.get(variable)})
    for (product, market, period), variable in lp.non_contract_sales.items():
        reduced_costs.append({"product_code": product, "period": period, "market_code": market,
                              "reduced_cost_usd_per_meter": lp.rc.get(variable)})
    return {"model": "relaxed_monthly_milp", "solver": certificate, "capacities": capacities, "reduced_costs": reduced_costs,
            "includes_lot_sequence": False}
