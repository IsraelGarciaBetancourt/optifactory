export type Evidence = {
  source: string;
  dataset_id?: string;
  dataset_filename?: string;
  run_id?: string | null;
  scope: string;
  rows: Record<string, unknown>[];
  truncated?: boolean;
  note?: string;
  filters?: Record<string, unknown>;
  aggregation?: { operation: string; column: string } | null;
  order_by?: string | null;
  direction?: string | null;
};

const labels: Record<string, string> = {
  optimization_context: "Supuestos del plan", capacity_policy_note: "Supuesto de capacidad", units: "Unidades del plan", objective: "Objetivo", non_contract_demand: "Regla de demanda sin contrato", capacity_policy: "Política de capacidad", flexibility: "Flexibilidad", solver_status: "Estado del cálculo", experiment_factors: "Factores de simulación", source_unit_rule: "Regla de unidades", currency_code: "Moneda",
  optimization_machine_plans: "Uso de máquinas", optimization_product_plans: "Plan por producto",
  optimization_market_sales: "Ventas por mercado", optimization_summary: "Resumen de la optimización",
  products: "Productos", machines: "Máquinas", markets: "Mercados", customers: "Clientes", periods: "Períodos",
  machine_capacities: "Capacidades de máquinas", operation_times: "Tiempos de operación", product_lot_costs: "Lotes y costos de producto",
  non_contract_prices: "Precios sin contrato", non_contract_demands: "Demanda sin contrato", contract_forecasts: "Pronósticos de contratos", contract_demands: "Demanda contractual",
  machine_code: "Máquina", product_code: "Producto", market_code: "Mercado", customer_code: "Cliente", contract_code: "Contrato",
  period: "Período", scenario: "Escenario", utilization_pct: "Utilización", production: "Producción", ending_inventory: "Inventario final",
  regular_capacity: "Capacidad regular", overtime_capacity: "Capacidad extraordinaria", regular_used: "Uso regular", overtime_used: "Uso extraordinario",
  machine_cost: "Costo de máquina", product_cost: "Costo de producto", holding_cost: "Costo de inventario", demand: "Demanda",
  contract_demand: "Demanda contractual", non_contract_sales: "Ventas sin contrato", available_demand: "Demanda disponible", accepted_sales: "Ventas aceptadas",
  unit_price: "Precio unitario", sales_price: "Precio de venta", revenue: "Ingresos", contract_revenue: "Ingresos por contrato", non_contract_revenue: "Ingresos sin contrato",
  modeled_margin: "Margen modelado", total_revenue: "Ingresos totales", total_cost: "Costo total", total_production: "Producción total",
  regular_machine_cost: "Costo de máquina regular", overtime_machine_cost: "Costo de máquina extraordinario", max_machine_utilization_pct: "Utilización máxima",
  contract_fulfillment_pct: "Cumplimiento de contrato", non_contract_service_rate_pct: "Atención de demanda sin contrato",
  contract_demand_fulfilled: "Demanda contractual atendida", non_contract_demand_available: "Demanda disponible sin contrato", non_contract_sales_accepted: "Ventas aceptadas sin contrato",
  currency: "Moneda", plan_type: "Tipo de plan", max_constraint_violation: "Violación máxima de restricciones", validation_tolerance: "Tolerancia de validación",
};
const operations: Record<string, string> = { sum: "Total", avg: "Promedio", min: "Mínimo", max: "Máximo", count: "Cantidad" };
export const label = (key: string) => labels[key] ?? key.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
export function columnLabel(column: string, item: Evidence): string {
  if (column === "valor" && item.aggregation) return `${operations[item.aggregation.operation] ?? "Resultado"} · ${label(item.aggregation.column)}`;
  return label(column);
}
export function displayValue(value: unknown, column: string, item?: Evidence): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "object") return JSON.stringify(value);
  const field = column === "valor" ? item?.aggregation?.operation === "count" ? "count" : item?.aggregation?.column ?? column : column;
  if (field.endsWith("_code") || ["currency", "plan_type"].includes(field)) return String(value);
  const numeric = typeof value === "number" || (typeof value === "string" && /^-?\d+(?:\.\d+)?$/.test(value));
  if (!numeric || !Number.isFinite(Number(value))) return String(value);
  const number = Number(value);
  if (number !== 0 && Math.abs(number) < 0.000001) return String(value) + (field.endsWith("_pct") ? " %" : "");
  const formatted = new Intl.NumberFormat("es-PE", { maximumFractionDigits: number !== 0 && Math.abs(number) < 0.01 ? 8 : 2 }).format(number);
  return field.endsWith("_pct") ? `${formatted} %` : formatted;
}

// Only describe values returned by the server; never infer a ranking without its requested order.
export function evidenceSummary(item: Evidence): string | null {
  if (item.note || !item.rows.length) return null;
  const first = item.rows[0];
  if (item.source === "optimization_summary" && first.modeled_margin != null && first.total_revenue != null && first.total_cost != null) {
    const currency = typeof first.currency === "string" ? ` ${first.currency}` : "";
    return `El plan registra un margen modelado de ${displayValue(first.modeled_margin, "modeled_margin")}${currency}, con ingresos de ${displayValue(first.total_revenue, "total_revenue")}${currency} y costos de ${displayValue(first.total_cost, "total_cost")}${currency}.`;
  }
  if (item.direction !== "desc" || !item.order_by) return null;
  const entity = ["machine_code", "product_code", "market_code", "customer_code"].find((key) => first[key] != null);
  const metric = item.order_by;
  if (!entity || first[metric] == null || !["valor", "utilization_pct", "production", "accepted_sales", "revenue"].includes(metric)) return null;
  const entityName: Record<string, string> = { machine_code: "La máquina", product_code: "El producto", market_code: "El mercado", customer_code: "El cliente" };
  const metricName = metric === "valor" && item.aggregation ? `${(operations[item.aggregation.operation] ?? "resultado").toLowerCase()} de ${label(item.aggregation.column).toLowerCase()}` : label(metric).toLowerCase();
  const period = first.period != null ? ` en el período ${displayValue(first.period, "period")}` : "";
  return `${entityName[entity]} ${displayValue(first[entity], entity)} aparece primero por ${metricName}${period}: ${displayValue(first[metric], metric, item)}.${item.aggregation?.operation === "avg" ? " Es un promedio aritmético de los registros consultados." : ""}`;
}
