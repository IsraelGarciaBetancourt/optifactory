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
  const terms = data.operation_times.filter(([key]) => key[1] === chosenMachine).map(([key, time]) => {
    const production = n(run.product_plans.find((item) => item.product_code === key[0] && item.period === chosenPeriod)?.production);
    return { product: key[0], time: n(time), production, load: n(time) * production };
  });
  const load = terms.reduce((total, item) => total + item.load, 0);
  const rates = data.machine_costs.find(([key]) => key[0] === chosenMachine)?.[1];
  const sales = run.market_sales.filter((item) => item.product_code === chosenProduct && item.period === chosenPeriod);
  return <section className="optimization-panel">
    <div className="optimization-panel-heading"><div><p className="eyebrow">Evidencia de la corrida {run.id}</p><h2>¿Cómo se calcula?</h2></div></div>
    <div className="optimization-rules"><label>Producto <select value={chosenProduct} onChange={(e) => setProduct(e.target.value)}>{data.products.map((item) => <option key={item}>{item}</option>)}</select></label><label>Máquina <select value={chosenMachine} onChange={(e) => setMachine(e.target.value)}>{data.machines.map((item) => <option key={item}>{item}</option>)}</select></label><label>Periodo <select value={chosenPeriod} onChange={(e) => setPeriod(Number(e.target.value))}>{data.periods.map((item) => <option key={item} value={item}>{item}</option>)}</select></label></div>
    {row && <><h3>Balance de inventario · {chosenProduct}, periodo {chosenPeriod}</h3><p>Inventario anterior + producción = contrato + venta opcional + inventario final</p><p>{fmt(prior)} + {fmt(n(row.production))} = {fmt(n(row.contract_demand))} + {fmt(n(row.non_contract_sales))} + {fmt(n(row.ending_inventory))}</p><p>Residuo con resultados guardados: {fmt(prior + n(row.production) - n(row.contract_demand) - n(row.non_contract_sales) - n(row.ending_inventory))}. Las cifras mostradas están redondeadas.</p></>}
    {row && <><h3>Ingresos y costos del producto</h3><p>Ingreso contractual: {fmt(n(row.contract_revenue))}. El contrato se satisface íntegramente y su precio efectivo ya incorpora el descuento seleccionado.</p><p>Costo de producto = producción {fmt(n(row.production))} × costo unitario {fmt(n(data.product_data[chosenProduct]?.cost))} = {fmt(n(row.product_cost))}. Costo de inventario = inventario final {fmt(n(row.ending_inventory))} × tarifa {fmt(n(data.holding_cost))} = {fmt(n(row.holding_cost))}.</p>{sales.length > 0 && <div className="resource-table optimization-table"><table><thead><tr><th scope="col">Mercado</th><th scope="col">Venta aceptada</th><th scope="col">Precio</th><th scope="col">Ingreso</th></tr></thead><tbody>{sales.map((sale) => <tr key={sale.market_code}><td>{sale.market_code}</td><td>{fmt(n(sale.accepted_sales))}</td><td>{fmt(n(sale.unit_price))}</td><td>{fmt(n(sale.revenue))}</td></tr>)}</tbody></table></div>}</>}
    {machineRow && <><h3>Carga de máquina · {chosenMachine}, periodo {chosenPeriod}</h3><div className="resource-table optimization-table"><table><thead><tr><th scope="col">Producto</th><th scope="col">Tiempo por unidad</th><th scope="col">Producción</th><th scope="col">Carga</th></tr></thead><tbody>{terms.map((term) => <tr key={term.product}><td>{term.product}</td><td>{fmt(term.time)}</td><td>{fmt(term.production)}</td><td>{fmt(term.load)}</td></tr>)}</tbody></table></div><p>Carga {fmt(load)} = uso regular {fmt(n(machineRow.regular_used))} + extraordinario {fmt(n(machineRow.overtime_used))}. Capacidades: regular {fmt(n(machineRow.regular_capacity))}, extraordinaria {fmt(n(machineRow.overtime_capacity))}.</p><p>Holgura total: {fmt(n(machineRow.regular_capacity) + n(machineRow.overtime_capacity) - load)}. La unidad aplicada se indica en la configuración guardada de esta corrida; el archivo no confirma la unidad física.</p>{rates && <p>Costo de máquina = {fmt(n(machineRow.regular_used))} × {fmt(n(rates[0]))} + {fmt(n(machineRow.overtime_used))} × {fmt(n(rates[0]))} × (1 + {fmt(n(rates[1]))}) = {fmt(n(machineRow.machine_cost))}.</p>}</>}
    <p>Residuo máximo de restricciones y dominios calculado antes de guardar: {fmt(n(run.result_summary.max_constraint_violation as number | string))}; tolerancia {fmt(n(run.result_summary.validation_tolerance as number | string))}.</p>
  </section>;
}
