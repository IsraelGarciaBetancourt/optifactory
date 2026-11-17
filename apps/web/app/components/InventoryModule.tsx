"use client";

import { ModuleGuide, ModuleRecovery } from "./ModuleGuide";

import { authenticatedFetch } from "../lib/api";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle, Archive, Boxes, Database, DollarSign, PackageCheck,
  RefreshCw, Scale,
} from "lucide-react";
import {
  Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";

import type { InventoryNumeric, InventoryOverview } from "../lib/inventory-types";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

function numeric(value: InventoryNumeric | null | undefined) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function number(value: InventoryNumeric | null | undefined, digits = 2) {
  return numeric(value).toLocaleString("es-PE", { maximumFractionDigits: digits });
}

function percent(value: InventoryNumeric | null | undefined) {
  return `${number(value)}%`;
}

function usd(value: InventoryNumeric | null | undefined) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(numeric(value));
}

function date(value: string) {
  return new Date(value).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

const statusLabels = { carried: "Con remanente", zero: "Cierre en cero", imbalance: "Revisar balance" };

export function InventoryModule() {
  const [data, setData] = useState<InventoryOverview | null>(null);
  const [selectedProduct, setSelectedProduct] = useState("");
  const [selectedPeriod, setSelectedPeriod] = useState("all");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadInventory = useCallback(async (runId?: string) => {
    setIsLoading(true);
    try {
      const query = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
      const response = await authenticatedFetch(`${apiBaseUrl}/inventory/overview${query}`, { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo consultar el plan de inventarios.");
      const overview = payload as InventoryOverview;
      setData(overview);
      setSelectedProduct((current) => overview.products.includes(current) ? current : overview.products[0] ?? "");
      setSelectedPeriod((current) => current === "all" || overview.periods.includes(Number(current)) ? current : "all");
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "No se pudo consultar el plan de inventarios.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => { loadInventory(); }, [loadInventory]);

  const productSummary = data?.product_summaries.find((row) => row.product_code === selectedProduct);
  const productRows = useMemo(() => data?.inventory_rows.filter((row) => row.product_code === selectedProduct).sort((a, b) => a.period - b.period) ?? [], [data, selectedProduct]);
  const visibleRows = useMemo(() => data?.inventory_rows.filter((row) => selectedPeriod === "all" || row.period === Number(selectedPeriod)) ?? [], [data, selectedPeriod]);
  const overviewChart = data?.period_summaries.map((row) => ({
    period: `P${row.period}`,
    production: numeric(row.production),
    contract: numeric(row.contract_demand),
    optional: numeric(row.non_contract_sales),
    inventory: numeric(row.ending_inventory),
  })) ?? [];
  const productChart = productRows.map((row) => ({
    period: `P${row.period}`,
    production: numeric(row.production),
    outflow: numeric(row.total_outflow),
    opening: numeric(row.opening_inventory),
    ending: numeric(row.ending_inventory),
  }));

  return <div className="module-view inventory-module-view">
    <section className="module-hero">
      <div className="module-hero-copy"><p className="eyebrow">Módulo 07</p><div className="module-title-row"><span><Boxes size={23} /></span><h1>Inventarios</h1></div><p>Consulta cuánto inventario entra, se produce, se vende y queda al final de cada periodo del plan seleccionado.</p></div>
      <span className="module-status available"><span className="connection-dot" />Operativo</span>
    </section>
    <ModuleGuide moduleId="inventory" />

    {data && data.selected_run.capacity_policy !== "first_period_constant_per_machine" && <section className="data-caveat"><div><strong>Plan calculado con reglas anteriores</strong><p>Esta ejecución no registra la política actual de capacidad constante; puede usar los valores variables del archivo. Ejecuta de nuevo el optimizador para aplicar la regla vigente.</p></div></section>}
    {data && <section className="active-source-strip"><Database size={17} /><div><small>Resultado seleccionado</small><strong>{data.dataset.original_filename}</strong></div><span>Escenario {data.selected_run.scenario} · {data.selected_run.contract_code} {percent(numeric(data.selected_run.flexibility) * 100)}</span><span>{data.selected_run.solver_name} {data.selected_run.solver_version ?? ""}</span><button type="button" onClick={() => loadInventory(data.selected_run.id)} disabled={isLoading} aria-label="Actualizar módulo"><RefreshCw size={16} className={isLoading ? "is-spinning" : ""} /></button></section>}

    {error && <section className="resource-state error"><AlertTriangle size={24} /><div><strong>No se pudo abrir el módulo</strong><p>{error}</p></div><button type="button" onClick={() => loadInventory()}>Reintentar</button></section>}
    {error && <ModuleRecovery needsPlan={true} />}
    {isLoading && !data && <section className="resource-state"><RefreshCw className="is-spinning" size={24} /><div><strong>Cargando inventarios</strong><p>Buscando el plan de inventario guardado.</p></div></section>}

    {data && <>
      <section className="planning-run-selector inventory-run-selector">
        <div><p className="eyebrow">Plan de origen</p><strong>Plan de producción guardado</strong><small>Finalizada {data.selected_run.finished_at ? date(data.selected_run.finished_at) : date(data.selected_run.created_at)}</small></div>
        <label>Selecciona un plan<select value={data.selected_run.id} onChange={(event) => loadInventory(event.target.value)} disabled={isLoading}>{data.available_runs.map((run) => <option value={run.id} key={run.id}>Escenario {run.scenario} · {run.contract_code} {percent(numeric(run.flexibility) * 100)} · {usd(run.objective_value)}</option>)}</select></label>
      </section>

      <section className="resource-metric-grid inventory-metrics">
        <InventoryMetric icon={<Archive size={19} />} label="Inventario al terminar el plan" value={number(data.summary.final_inventory_total)} detail={`${data.summary.products_without_final_stock} productos cierran en cero`} />
        <InventoryMetric icon={<PackageCheck size={19} />} label="Mayor inventario al cierre" value={number(data.summary.peak_total_inventory)} detail={data.summary.peak_inventory_period ? `Periodo ${data.summary.peak_inventory_period}` : "Sin periodos"} />
        <InventoryMetric icon={<DollarSign size={19} />} label="Costo de almacenamiento" value={usd(data.summary.total_holding_cost)} detail="Suma de todos los periodos" />
        <InventoryMetric icon={<Scale size={19} />} label="Diferencia en el balance" value={number(data.summary.max_abs_balance_variance, 8)} detail="Valor máximo; debe ser cercano a cero" />
      </section>

      <section className="planning-grid inventory-overview-grid">
        <article className="planning-panel">
          <div className="planning-heading"><div><p className="eyebrow">Horizonte completo</p><h2>Producción, salidas e inventario final</h2></div><span>{data.summary.period_count} periodos</span></div>
          <p className="inventory-reading-help">Las barras muestran lo producido y vendido en cada periodo. La línea indica lo que queda almacenado al terminarlo.</p><div className="inventory-chart"><ResponsiveContainer width="100%" height="100%"><ComposedChart data={overviewChart}><CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" /><XAxis dataKey="period" tick={{ fontSize: 12 }} /><YAxis tick={{ fontSize: 12 }} /><Tooltip formatter={(value) => number(value as number)} /><Legend wrapperStyle={{ fontSize: 12 }} /><Bar dataKey="production" name="Producción" fill="#356bc4" /><Bar dataKey="contract" name="Contrato" stackId="outflow" fill="#7657c8" /><Bar dataKey="optional" name="Sin contrato" stackId="outflow" fill="#2ead96" /><Line type="monotone" dataKey="inventory" name="Inventario final" stroke="#ed8b2d" strokeWidth={2} dot={{ r: 3 }} /></ComposedChart></ResponsiveContainer></div>
        </article>

        <article className="planning-panel inventory-balance-card">
          <div className="planning-heading"><div><p className="eyebrow">Balance acumulado</p><h2>Entradas y salidas</h2></div><span>Plan seleccionado</span></div>
          <div className="inventory-balance-list"><div><span>Inventario inicial</span><strong>+{number(data.summary.initial_inventory_total)}</strong></div><div><span>Producción total</span><strong>+{number(data.summary.total_production)}</strong></div><div><span>Demanda contractual</span><strong>−{number(data.summary.total_contract_demand)}</strong></div><div><span>Ventas no contractuales</span><strong>−{number(data.summary.total_non_contract_sales)}</strong></div><div className="inventory-balance-total"><span>Inventario final</span><strong>{number(data.summary.final_inventory_total)}</strong></div></div>
          <p className="inventory-balance-note">Inventario inicial + producción − ventas = inventario al terminar el plan. El costo se calcula sobre lo almacenado al final de cada periodo.</p>
        </article>
      </section>

      <section className="planning-panel inventory-products-panel">
        <div className="planning-heading"><div><p className="eyebrow">Resumen por producto</p><h2>Inventario y costo por producto</h2></div><span>{data.products.length} productos</span></div>
        <p className="inventory-reading-help">Selecciona un producto para consultar su evolución y el detalle de cada periodo.</p><div className="inventory-product-grid">{data.product_summaries.map((product) => <button type="button" className={selectedProduct === product.product_code ? "selected" : ""} aria-pressed={selectedProduct === product.product_code} key={product.product_code} onClick={() => setSelectedProduct(product.product_code)}><span className="inventory-product-code">{product.product_code}</span><div><small>Inventario final</small><strong>{number(product.final_inventory)}</strong><p>Máximo {number(product.peak_inventory)} · Costo {usd(product.holding_cost)}</p></div><span className={`inventory-status ${product.status}`}>{statusLabels[product.status]}</span></button>)}</div>
      </section>

      <section className="planning-panel inventory-product-detail">
        <div className="planning-heading"><div><p className="eyebrow">Detalle del producto</p><h2>Producto {selectedProduct}</h2></div><label>Producto<select value={selectedProduct} onChange={(event) => setSelectedProduct(event.target.value)}>{data.products.map((product) => <option value={product} key={product}>{product}</option>)}</select></label></div>
        {productSummary && <div className="machine-planning-summary inventory-product-summary"><article><small>Inventario inicial</small><strong>{number(productSummary.initial_inventory)}</strong></article><article><small>Producción total</small><strong>{number(productSummary.total_production)}</strong></article><article><small>Salidas totales</small><strong>{number(productSummary.total_outflow)}</strong></article><article><small>Inventario final</small><strong>{number(productSummary.final_inventory)}</strong></article><article><small>Costo acumulado</small><strong>{usd(productSummary.holding_cost)}</strong></article></div>}
        <p className="inventory-reading-help">Para este producto, las barras muestran producción y ventas; las líneas comparan el inventario al inicio y al final de cada periodo.</p><div className="inventory-product-chart"><ResponsiveContainer width="100%" height="100%"><ComposedChart data={productChart}><CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" /><XAxis dataKey="period" tick={{ fontSize: 12 }} /><YAxis tick={{ fontSize: 12 }} /><Tooltip formatter={(value) => number(value as number)} /><Legend wrapperStyle={{ fontSize: 12 }} /><Bar dataKey="production" name="Producción" fill="#3974cf" /><Bar dataKey="outflow" name="Salida total" fill="#38ae99" /><Line type="monotone" dataKey="opening" name="Inventario inicial" stroke="#8a69cc" strokeWidth={2} /><Line type="monotone" dataKey="ending" name="Inventario final" stroke="#eb8b31" strokeWidth={2} /></ComposedChart></ResponsiveContainer></div>
        <div className="resource-table inventory-detail-table"><table><thead><tr><th scope="col">Periodo</th><th scope="col">Inventario inicial</th><th scope="col">Producción</th><th scope="col">Disponible</th><th scope="col">Contrato</th><th scope="col">Sin contrato</th><th scope="col">Inventario final</th><th scope="col">Costo</th><th scope="col">Estado</th></tr></thead><tbody>{productRows.map((row) => <tr key={row.period}><td>{row.period}</td><td>{number(row.opening_inventory)}</td><td>{number(row.production)}</td><td>{number(row.available_inventory)}</td><td>{number(row.contract_demand)}</td><td>{number(row.non_contract_sales)}</td><td><strong>{number(row.ending_inventory)}</strong></td><td>{usd(row.holding_cost)}</td><td><span className={`inventory-status ${row.status}`}>{statusLabels[row.status]}</span></td></tr>)}</tbody></table></div>
      </section>

      <section className="planning-panel inventory-all-rows">
        <div className="planning-heading"><div><p className="eyebrow">Revisión del balance</p><h2>Producto y periodo</h2></div><label>Periodo<select value={selectedPeriod} onChange={(event) => setSelectedPeriod(event.target.value)}><option value="all">Todos</option>{data.periods.map((period) => <option value={period} key={period}>Periodo {period}</option>)}</select></label></div>
        <div className="resource-table inventory-detail-table"><table><thead><tr><th scope="col">Producto</th><th scope="col">Periodo</th><th scope="col">Inicial</th><th scope="col">Producción</th><th scope="col">Salida total</th><th scope="col">Final</th><th scope="col">Desviación</th><th scope="col">Estado</th></tr></thead><tbody>{visibleRows.map((row) => <tr key={`${row.product_code}-${row.period}`}><td><span className="table-code">{row.product_code}</span></td><td>{row.period}</td><td>{number(row.opening_inventory)}</td><td>{number(row.production)}</td><td>{number(row.total_outflow)}</td><td>{number(row.ending_inventory)}</td><td>{number(row.balance_variance, 8)}</td><td><span className={`inventory-status ${row.status}`}>{statusLabels[row.status]}</span></td></tr>)}</tbody></table></div>
      </section>

      <section className="data-caveat inventory-caveat"><AlertTriangle size={18} /><div><strong>Inventario planificado, no registro físico de almacén</strong><p>Estos valores pertenecen al escenario optimizado y no demuestran movimientos históricos. El archivo no incluye capacidad máxima del almacén, stock de seguridad, caducidad ni ubicaciones físicas; por eso el módulo no calcula ocupación porcentual. {data.assumptions.zero_inventory_note} Los importes se muestran en USD por supuesto del proyecto.</p></div></section>
    </>}
  </div>;
}

function InventoryMetric({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: string; detail: string }) {
  return <article><span className="resource-metric-icon inventory">{icon}</span><div><small>{label}</small><strong>{value}</strong><p>{detail}</p></div></article>;
}
