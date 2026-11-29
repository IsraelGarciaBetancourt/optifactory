import type { ProductionResourcesOverview } from "./production-resources-types";

export function summarizeBaseCapacity({ periods, machines }: Pick<ProductionResourcesOverview, "periods" | "machines">) {
  if (!periods.length || !machines.length) return null;
  const period = Math.min(...periods);
  const capacities = machines.flatMap((machine) => {
    const capacity = machine.capacities.find((item) => item.period === period);
    if (!capacity) return [];
    const regular = Number(capacity.regular_time);
    const overtime = Number(capacity.overtime);
    if (![regular, overtime].every((time) => Number.isFinite(time) && time >= 0)) return [];
    return [{ regular, overtime }];
  });
  if (capacities.length !== machines.length) return null;
  const first = capacities[0];
  const totals = capacities.map(({ regular, overtime }) => regular + overtime);
  return {
    period,
    minTotal: Math.min(...totals),
    maxTotal: Math.max(...totals),
    uniform: capacities.every(({ regular, overtime }) => regular === first.regular && overtime === first.overtime) ? first : null,
  };
}
