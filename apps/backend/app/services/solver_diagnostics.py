from math import isfinite
from time import monotonic

from pyomo.environ import Constraint, Objective, SolverFactory, Var, value
from pyomo.opt import TerminationCondition
from pyomo.contrib.solver.common.util import NoFeasibleSolutionError

class OptimizationSolveError(RuntimeError):
    def __init__(self, message: str, code: str = "SOLVER_ERROR") -> None:
        super().__init__(message)
        self.code = code


def solution_residuals(model):
    maxima: dict[str, float] = {}
    normalized: dict[str, float] = {}

    def check(family, quantity, lower, upper):
        lo = value(lower) if lower is not None else None
        hi = value(upper) if upper is not None else None
        violation = max(0.0, 0 if lo is None else lo - quantity, 0 if hi is None else quantity - hi)
        tolerance = 0.000001 + 0.000000001 * max(abs(quantity), abs(lo or 0), abs(hi or 0))
        maxima[family] = max(maxima.get(family, 0.0), violation)
        normalized[family] = max(normalized.get(family, 0.0), violation / tolerance)

    for row in model.component_data_objects(Constraint, active=True):
        check(row.parent_component().local_name, value(row.body), row.lower, row.upper)
    for variable in model.component_data_objects(Var, active=True):
        quantity = value(variable)
        check("variable_bounds", quantity, variable.lb, variable.ub)
        if variable.is_integer():
            check("integrality", quantity, round(quantity), round(quantity))
    return maxima, normalized


def solve_with_diagnostics(model, *, label: str, time_limit: int = 30, relative_gap: float = 0.0001):
    solver = SolverFactory("highs")
    solver.options["time_limit"] = time_limit
    solver.options["mip_rel_gap"] = relative_gap
    started = monotonic()
    try:
        result = solver.solve(model, tee=False)
    except NoFeasibleSolutionError:
        result = solver.solve(model, tee=False, load_solutions=False)
        raise OptimizationSolveError(f"HiGHS no encontró solución en {label}: {result.solver.termination_condition}.") from None
    status = result.solver.termination_condition
    if status not in (TerminationCondition.optimal, TerminationCondition.feasible, TerminationCondition.maxTimeLimit):
        raise OptimizationSolveError(f"HiGHS no encontró solución en {label}: {status}.")
    objective = float(value(next(model.component_data_objects(Objective, active=True))))
    upper = result.problem.upper_bound
    upper = max(objective, float(upper)) if upper is not None and isfinite(upper) else None
    gap = None if upper is None else (upper - objective) / max(1.0, abs(objective))
    residuals, normalized = solution_residuals(model)
    if max(normalized.values(), default=0.0) > 1:
        raise OptimizationSolveError(f"HiGHS devolvió una solución que incumple las restricciones en {label}.")
    return {
        "status": str(status), "optimal_within_tolerance": status == TerminationCondition.optimal,
        "objective": objective, "upper_bound": upper, "relative_gap": gap, "configured_relative_gap": relative_gap,
        "elapsed_seconds": round(monotonic() - started, 3), "residuals_by_family": residuals,
        "max_constraint_violation": max(residuals.values(), default=0.0),
    }
