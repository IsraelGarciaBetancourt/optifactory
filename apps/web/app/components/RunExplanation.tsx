"use client";

import { useState } from "react";
import type { OptimizationRunDetail } from "../lib/production-optimization-types";

type ModelData = {
  products: string[];
  machines: string[];
  periods: number[];
  product_data: Record<string, { initial_stock: string; cost: string }>;
  holding_cost: string;
  machine_costs: [[string], [string, string]][];
  operation_times: [[string, string], string][];
};

const n = (value: number | string | undefined) => Number(value ?? 0);
const fmt = (value: number) => value.toLocaleString("es-PE", { maximumFractionDigits: 6 });

export function RunExplanation({ run }: { run: OptimizationRunDetail }) {
  const data = run.input_snapshot.model_data as ModelData | undefined;
  const [product, setProduct] = useState("");
  const [machine, setMachine] = useState("");
  const [period, setPeriod] = useState(0);
  if (!data) return <section className="optimization-panel"><h2>¿Cómo se calcula?</h2><p>Esta ejecución anterior no guarda los coeficientes necesarios para reconstruir los cálculos. Ejecuta el modelo de nuevo para verlos.</p></section>;
  const chosenProduct = data.products.includes(product) ? product : data.products[0];
  const chosenMachine = data.machines.includes(machine) ? machine : data.machines[0];
  const chosenPeriod = data.periods.includes(period) ? period : data.periods[0];
  const row = run.product_plans.find((item) => item.product_code === chosenProduct && item.period === chosenPeriod);
  const priorPeriod = data.periods[data.periods.indexOf(chosenPeriod) - 1];
  const prior = priorPeriod === undefined ? n(data.product_data[chosenProduct]?.initial_stock) : n(run.product_plans.find((item) => item.product_code === chosenProduct && item.period === priorPeriod)?.ending_inventory);
  const machineRow = run.machine_plans.find((item) => item.machine_code === chosenMachine && item.period === chosenPeriod);
  const lp = run.input_snapshot.lp_sensitivity;
  const duals = lp?.capacities?.filter((item) => item.machine_code === chosenMachine && item.period === chosenPeriod) ?? [];
  const reducedCosts = lp?.reduced_costs?.filter((item) => item.product_code === chosenProduct && item.period === chosenPeriod) ?? [];
  const terms = data.operation_times.filter(([key]) => key[1] === chosenMachine).map(([key, time]) => {
    const production = n(run.product_plans.find((item) => item.product_code === key[0] && item.period === chosenPeriod)?.production);
    return { product: key[0], time: n(time), production, load: n(time) * production };
  });
  const load = terms.reduce((total, item) => total + item.load, 0);
  const recorded = run.input_snapshot.machine_workload?.find((item) => item.machine_code === chosenMachine && item.period === chosenPeriod);
  const used = n(machineRow?.regular_used) + n(machineRow?.overtime_used);
  const activation = run.input_snapshot.production_activations?.find((item) => item.product_code === chosenProduct && item.period === chosenPeriod);
  const rates = data.machine_costs.find(([key]) => key[0] === chosenMachine)?.[1];
  const sales = run.market_sales.filter((item) => item.product_code === chosenProduct && item.period === chosenPeriod);
  return <section className="optimization-panel">
    <div className="optimization-panel-heading"><div><p className="eyebrow">Evidencia de la corrida {run.id}</p><h2>¿Cómo se calcula?</h2></div></div>
    <details><summary>Opciones aplicadas en esta corrida</summary><dl>
      {Object.entries((run.input_snapshot.model_options ?? {}) as Record<string, string | boolean>).map(([key, value]) => <div key={key}><dt>{({
        enforce_min_lot: "Exigir lote mínimo", min_lot_multiplier: "Multiplicador de lote mínimo", stockout_penalty: "Penalización opcional (USD/m)",
        min_optional_service_pct: "Servicio opcional mínimo (%)", maintenance_mode: "Estrategia de mantenimiento",
        changeover_time_per_lot: "Tiempo de cambio (s)", setup_cost_per_lot: "Costo de cambio (USD)",
        validate_schedule: "Validar con el 3D", objective_mode: "Objetivo", downtime_pct: "Paradas ingresadas (%)",
        maintenance_cost_per_machine: "Costo fijo ingresado por máquina (USD)",
      } as Record<string, string>)[key] ?? key}</dt><dd>{value === true ? "Sí" : value === false ? "No" : value}</dd></div>)}
      {run.result_summary.downtime_pct_applied != null && <div><dt>Paradas del perfil aplicado (%)</dt><dd>{run.result_summary.downtime_pct_applied}</dd></div>}
    </dl></details>
    <div className="optimization-rules"><label>Producto <select value={chosenProduct} onChange={(e) => setProduct(e.target.value)}>{data.products.map((item) => <option key={item}>{item}</option>)}</select></label><label>Máquina <select value={chosenMachine} onChange={(e) => setMachine(e.target.value)}>{data.machines.map((item) => <option key={item}>{item}</option>)}</select></label><label>Periodo <select value={chosenPeriod} onChange={(e) => setPeriod(Number(e.target.value))}>{data.periods.map((item) => <option key={item} value={item}>{item}</option>)}</select></label></div>
    {row && <><h3>Balance de inventario · {chosenProduct}, periodo {chosenPeriod}</h3><p>Inventario anterior + producción = contrato + venta opcional + inventario final</p><p>{fmt(prior)} + {fmt(n(row.production))} = {fmt(n(row.contract_demand))} + {fmt(n(row.non_contract_sales))} + {fmt(n(row.ending_inventory))}</p><p>Residuo con resultados guardados: {fmt(prior + n(row.production) - n(row.contract_demand) - n(row.non_contract_sales) - n(row.ending_inventory))}. Las cifras mostradas están redondeadas.</p></>}
    {row && <><h3>Ingresos y costos del producto</h3><p>Ingreso contractual: {fmt(n(row.contract_revenue))}. El contrato se satisface íntegramente y su precio efectivo ya incorpora el descuento seleccionado.</p><p>Costo de producto = producción {fmt(n(row.production))} × costo unitario {fmt(n(data.product_data[chosenProduct]?.cost))} = {fmt(n(row.product_cost))}. Costo de inventario = inventario final {fmt(n(row.ending_inventory))} × tarifa {fmt(n(data.holding_cost))} = {fmt(n(row.holding_cost))}.</p>{sales.length > 0 && <div className="resource-table optimization-table"><table><thead><tr><th scope="col">Mercado</th><th scope="col">Venta aceptada</th><th scope="col">Precio</th><th scope="col">Ingreso</th></tr></thead><tbody>{sales.map((sale) => <tr key={sale.market_code}><td>{sale.market_code}</td><td>{fmt(n(sale.accepted_sales))}</td><td>{fmt(n(sale.unit_price))}</td><td>{fmt(n(sale.revenue))}</td></tr>)}</tbody></table></div>}</>}
    {activation && <p>Activación mensual de {chosenProduct} · y = {activation.active}.</p>}
    {machineRow && <><h3>Carga de máquina · {chosenMachine}, periodo {chosenPeriod}</h3><div className="resource-table optimization-table" role="region" aria-label="Carga de proceso por producto" tabIndex={0}><table><thead><tr><th scope="col">Producto</th><th scope="col">Tiempo de proceso (s/m)</th><th scope="col">Producción (m)</th><th scope="col">Carga de proceso (s)</th></tr></thead><tbody>{terms.map((term) => <tr key={term.product}><th scope="row">{term.product}</th><td>{fmt(term.time)}</td><td>{fmt(term.production)}</td><td>{fmt(term.load)}</td></tr>)}</tbody></table></div>
      <p>{recorded ? `Proceso ${fmt(n(recorded.processing_seconds))} s + preparación ${fmt(n(recorded.setup_seconds))} s = uso total ${fmt(used)} s.` : `Proceso calculado ${fmt(load)} s. Uso total guardado ${fmt(used)} s. La corrida no registró el desglose de preparación.`}</p>
      <p>Regular {fmt(n(machineRow.regular_used))} / {fmt(n(machineRow.regular_capacity))} s · Extra {fmt(n(machineRow.overtime_used))} / {fmt(n(machineRow.overtime_capacity))} s · Holgura total {fmt(n(machineRow.regular_capacity) + n(machineRow.overtime_capacity) - used)} s.</p>
      {rates && <p>Costo de máquina = {fmt(n(machineRow.regular_used))} × {fmt(n(rates[0]))} + {fmt(n(machineRow.overtime_used))} × {fmt(n(rates[0]))} × (1 + {fmt(n(rates[1]))}) = {fmt(n(machineRow.machine_cost))} USD.</p>}</>}
    <p>Residuo máximo de restricciones y dominios calculado antes de guardar: {fmt(n(run.result_summary.max_constraint_violation as number | string))}; tolerancia {fmt(n(run.result_summary.validation_tolerance as number | string))}.</p>
    {run.result_summary.aggregate_objective_za != null && (
      <details open>
        <summary>Puente económico (Z_A → Z_ef), trazabilidad y certificado de secuencia</summary>
        <p>
          <strong>Modo:</strong> {String(run.result_summary.optimization_mode ?? "legacy")} ·{" "}
          <strong>Estado:</strong> <code>{run.solver_status ?? "—"}</code>
          {run.result_summary.engine_fingerprint && <> · <strong>Huella motor:</strong> <code>{String(run.result_summary.engine_fingerprint).slice(0, 20)}…</code></>}
        </p>
        <div className="resource-table optimization-table">
          <table>
            <thead><tr><th scope="col">Magnitud económica</th><th scope="col">Valor (USD)</th><th scope="col">Significado</th></tr></thead>
            <tbody>
              <tr><th scope="row">M_A (Margen agregado MILP)</th><td>{fmt(n(run.result_summary.aggregate_margin_ma as number))}</td><td>Ingresos menos costos del MILP agregado con cota k_mt.</td></tr>
              <tr><th scope="row">Z_A (Objetivo agregado MILP)</th><td>{fmt(n(run.result_summary.aggregate_objective_za as number))}</td><td>M_A − P_N (penalización opcional {fmt(n(run.result_summary.optional_penalty_pn as number))}).</td></tr>
              <tr><th scope="row">M_seq (Margen efectivo validado)</th><td>{fmt(n(run.result_summary.effective_margin_mseq as number))}</td><td>Incorpora uso, cambios y reparaciones efectivas de la secuencia.</td></tr>
              <tr><th scope="row">Z_ef (Resultado efectivo penalizado)</th><td><strong>{fmt(n(run.result_summary.effective_objective_zef as number))}</strong></td><td>M_seq − P_N · valor objetivo oficial persistido de la corrida.</td></tr>
              <tr><th scope="row">Mantenimiento fijo / reparaciones</th><td>{fmt(n(run.result_summary.maintenance_fixed_cost as number))} / {fmt(n(run.result_summary.maintenance_repair_cost as number))}</td><td>{Number(run.result_summary.maintenance_events_count ?? 0)} eventos de falla simulados.</td></tr>
            </tbody>
          </table>
        </div>
      </details>
    )}
    <details><summary>Sensibilidad de la relajación lineal (LP) e interpretación concreta</summary>
      <p>La relajación LP permite activaciones fraccionarias (0 ≤ y_pt ≤ 1) y conserva los coeficientes del modelo mensual agregado. Sus precios sombra miden el cambio marginal en el objetivo LP por cada segundo adicional de capacidad manteniendo fija la base; no equivalen a una reoptimización discreta MILP con lotes mínimos ni a la capa de secuenciación DES.</p>
      {lp?.solver ? (() => {
        const topBinding = [...(lp.capacities ?? [])]
          .filter((c) => c.shadow_price_usd_per_second != null && Math.abs(c.shadow_price_usd_per_second) > 1e-6)
          .sort((a, b) => Math.abs(b.shadow_price_usd_per_second ?? 0) - Math.abs(a.shadow_price_usd_per_second ?? 0))[0];
        return <>
          <p>Cota superior de la relajación LP · USD {fmt(lp.solver.objective)}</p>
          {topBinding && (
            <p role="note">
              <strong>Ejemplo concreto en esta corrida:</strong> el límite <code>{topBinding.capacity_type}</code> de la máquina{" "}
              <strong>{topBinding.machine_code}</strong> en el mes <strong>{topBinding.period}</strong> está saturado (holgura{" "}
              {fmt(topBinding.slack_seconds)} s) con precio sombra de{" "}
              <strong>{fmt(topBinding.shadow_price_usd_per_second ?? 0)} USD/s</strong>{" "}
              ({fmt((topBinding.shadow_price_usd_per_second ?? 0) * 3600)} USD/hora) en la relajación LP.
            </p>
          )}
          <div className="resource-table" role="region" aria-label="Precios sombra de capacidad" tabIndex={0}><table><caption>Máquina {chosenMachine} · Mes {chosenPeriod}</caption>
            <thead><tr><th scope="col">Límite</th><th scope="col">Holgura (s)</th><th scope="col">Precio sombra (USD/s)</th></tr></thead>
            <tbody>{duals.map(row => <tr key={row.capacity_type}><th scope="row">{row.capacity_type}</th><td>{fmt(row.slack_seconds)}</td><td>{row.shadow_price_usd_per_second == null ? "Sin dual" : fmt(row.shadow_price_usd_per_second)}</td></tr>)}</tbody>
          </table></div>
          <div className="resource-table" role="region" aria-label="Costos reducidos" tabIndex={0}><table><caption>Cable {chosenProduct} · Mes {chosenPeriod}</caption>
            <thead><tr><th scope="col">Variable</th><th scope="col">Costo reducido (USD/m)</th></tr></thead>
            <tbody>{reducedCosts.map(row => <tr key={row.market_code ?? "production"}><th scope="row">{row.market_code == null ? "Producción" : `Venta en ${row.market_code}`}</th><td>{row.reduced_cost_usd_per_meter == null ? "No disponible" : fmt(row.reduced_cost_usd_per_meter)}</td></tr>)}</tbody>
          </table></div>
        </>;
      })() : <p>{lp?.error ?? "La corrida seleccionada no guardó un análisis LP. Ejecuta una corrida nueva para consultarlo."}</p>}
    </details>
  </section>;
}
