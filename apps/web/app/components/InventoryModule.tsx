"use client";

import { FocusBanner } from "./FocusBanner";
import { ModuleGuide, ModuleRecovery } from "./ModuleGuide";
import { authenticatedFetch } from "../lib/api";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Archive,
  Boxes,
  CheckCircle2,
  Database,
  DollarSign,
  PackageCheck,
  RefreshCw,
  Scale,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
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

type InventoryTab = "balance" | "forecast" | "deficiencies";

type InventoryAnalyticsPayload = {
  inventory_registration: {
    registered: boolean;
    source_table: string;
    balance_equation: string;
    holding_cost_rate: number;
    initial_stock_by_product: Record<string, number>;
    explanation: string;
  };
  forecast: {
    selected_method: "holt" | "ses" | "sma" | "expected_scenarios";
    selected_method_label: string;
    recommended_method: string;
    recommended_method_label: string;
    recommended_rationale: string;
    model_comparison: Array<{
      method: string;
      label: string;
      mae: number;
      rmse: number;
      mape_pct: number;
      bias: number;
      next_period_forecast: number;
      is_recommended: boolean;
    }>;
    aggregate_series: Array<{
      period: number;
      label: string;
      actual: number | null;
      forecast: number;
      expected_scenarios: number;
      lower_90: number | null;
      upper_90: number | null;
      is_future: boolean;
      error: number | null;
    }>;
    product_forecasts: Array<{
      product_code: string;
      total_demand: number;
      avg_period_demand: number;
      mae: number;
      rmse: number;
      mape_pct: number;
      next_period_forecast: number;
      horizon_total_forecast: number;
      trend_direction: string;
      series: Array<{ period: number; label: string; actual: number | null; forecast: number; is_future: boolean }>;
    }>;
    contract_forecast_accuracy: { mae: number; rmse: number; mape_pct: number; bias: number };
  };
  stockout: {
    summary: {
      total_optional_demand: number;
      total_accepted_sales: number;
      total_unmet_units: number;
      profitable_unmet_units: number;
      unprofitable_rejected_units: number;
      lost_revenue_usd: number;
      total_opportunity_cost_usd: number;
      service_rate_pct: number;
      stockout_events_count: number;
      zero_stock_risk_periods: number;
    };
    details: Array<{
      product_code: string;
      market_code: string;
      period: number;
      available_demand: number;
      accepted_sales: number;
      unmet_demand: number;
      unit_price: number;
      unit_cost: number;
      unit_margin: number;
      lost_revenue: number;
      opportunity_cost: number;
      reason: string;
    }>;
  };
  overstock: {
    coverage_ratio: number;
    summary: {
      total_overstock_units: number;
      immobilized_capital_usd: number;
      excess_holding_cost_usd: number;
      total_overstock_impact_usd: number;
      overstock_product_periods: number;
    };
    by_product: Array<{
      product_code: string;
      avg_inventory: number;
      total_outflow: number;
      turnover_ratio: number | null;
      overstock_units: number;
      overstock_periods: number;
      immobilized_capital: number;
      excess_holding_cost: number;
    }>;
    details: Array<{
      product_code: string;
      period: number;
      ending_inventory: number;
      next_period_demand: number;
      target_ceiling: number;
      overstock_units: number;
      coverage_periods: number;
      immobilized_capital: number;
      excess_holding_cost: number;
      status: string;
    }>;
  };
  product_comparison: Array<{
    product_code: string;
    stockout_opportunity_cost: number;
    stockout_unmet_units: number;
    overstock_immobilized_capital: number;
    overstock_holding_cost: number;
    overstock_units: number;
  }>;
};

export function InventoryModule() {
  const [activeTab, setActiveTab] = useState<InventoryTab>("balance");
  const [data, setData] = useState<InventoryOverview | null>(null);
  const [analytics, setAnalytics] = useState<InventoryAnalyticsPayload | null>(null);
  const [selectedProduct, setSelectedProduct] = useState("");
  const [selectedPeriod, setSelectedPeriod] = useState("all");
  const [isLoading, setIsLoading] = useState(true);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Forecast & Deficiency tunable controls
  const [method, setMethod] = useState<"holt" | "ses" | "sma" | "expected_scenarios">("holt");
  const [forecastProductFilter, setForecastProductFilter] = useState("all");
  const [alpha, setAlpha] = useState("0.35");
  const [beta, setBeta] = useState("0.20");
  const [horizon, setHorizon] = useState("3");
  const [coverageRatio, setCoverageRatio] = useState("1.5");

  const loadAnalytics = useCallback(async (runId: string) => {
    setAnalyticsLoading(true);
    try {
      const qs = new URLSearchParams({
        run_id: runId,
        method,
        alpha: String(Math.min(0.95, Math.max(0.05, Number(alpha) || 0.35))),
        beta: String(Math.min(0.95, Math.max(0.05, Number(beta) || 0.20))),
        forecast_horizon: String(Math.min(6, Math.max(1, Number(horizon) || 3))),
        overstock_coverage_ratio: String(Math.min(4.0, Math.max(0.5, Number(coverageRatio) || 1.5))),
      });
      const res = await authenticatedFetch(`${apiBaseUrl}/inventory/analytics?${qs.toString()}`, { cache: "no-store" });
      if (res.ok) {
        setAnalytics((await res.json()) as InventoryAnalyticsPayload);
      }
    } finally {
      setAnalyticsLoading(false);
    }
  }, [method, alpha, beta, horizon, coverageRatio]);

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
      void loadAnalytics(overview.selected_run.id);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "No se pudo consultar el plan de inventarios.");
    } finally {
      setIsLoading(false);
    }
  }, [loadAnalytics]);

  useEffect(() => { loadInventory(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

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

  const activeForecastSeries = useMemo(() => {
    if (!analytics) return [];
    if (forecastProductFilter === "all") return analytics.forecast.aggregate_series;
    const prod = analytics.forecast.product_forecasts.find((p) => p.product_code === forecastProductFilter);
    return prod ? prod.series : analytics.forecast.aggregate_series;
  }, [analytics, forecastProductFilter]);

  return (
    <div className="module-view inventory-module-view">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">Módulo 07</p>
          <div className="module-title-row"><span><Boxes size={23} /></span><h1>Inventarios, Forecast, Stockout y Overstock</h1></div>
          <p>Verifica el registro de stock, compara métodos de pronóstico de demanda y mide costos de oportunidad por stockout o exceso.</p>
        </div>
        <span className="module-status available"><span className="connection-dot" />Operativo · Forecast & Riesgos</span>
      </section>
      <ModuleGuide moduleId="inventory" />
      <FocusBanner />

      {data && data.selected_run.capacity_policy !== "first_period_constant_per_machine" && (
        <section className="data-caveat"><div><strong>Plan calculado con reglas anteriores</strong><p>Esta ejecución no registra la política actual de capacidad constante. Ejecuta de nuevo el optimizador para aplicar la regla vigente.</p></div></section>
      )}
      {data && (
        <section className="active-source-strip">
          <Database size={17} />
          <div><small>Resultado seleccionado</small><strong>{data.dataset.original_filename}</strong></div>
          <span>Escenario {data.selected_run.scenario} · {data.selected_run.contract_code} {percent(numeric(data.selected_run.flexibility) * 100)}</span>
          <span>{data.selected_run.solver_name} {data.selected_run.solver_version ?? ""}</span>
          <button type="button" onClick={() => loadInventory(data.selected_run.id)} disabled={isLoading} aria-label="Actualizar módulo"><RefreshCw size={16} className={isLoading ? "is-spinning" : ""} /></button>
        </section>
      )}

      {error && <section className="resource-state error"><AlertTriangle size={24} /><div><strong>No se pudo abrir el módulo</strong><p>{error}</p></div><button type="button" onClick={() => loadInventory()}>Reintentar</button></section>}
      {error && <ModuleRecovery needsPlan={true} />}
      {isLoading && !data && <section className="resource-state"><RefreshCw className="is-spinning" size={24} /><div><strong>Cargando inventarios</strong><p>Buscando el plan de inventario guardado.</p></div></section>}

      {data && (
        <>
          <section className="planning-run-selector inventory-run-selector">
            <div><p className="eyebrow">Plan de origen</p><strong>Plan de producción guardado</strong><small>Finalizada {data.selected_run.finished_at ? date(data.selected_run.finished_at) : date(data.selected_run.created_at)}</small></div>
            <label>Selecciona un plan
              <select value={data.selected_run.id} onChange={(event) => loadInventory(event.target.value)} disabled={isLoading}>
                {data.available_runs.map((run) => <option value={run.id} key={run.id}>Escenario {run.scenario} · {run.contract_code} {percent(numeric(run.flexibility) * 100)} · {usd(run.objective_value)}</option>)}
              </select>
            </label>
          </section>

          {analytics?.inventory_registration && (
            <section className="optimization-assumption" style={{ marginTop: 14 }}>
              <CheckCircle2 size={18} />
              <p>
                <strong>¿Se registra inventario? Sí.</strong> {analytics.inventory_registration.explanation}{" "}
                Fuente: <code>{analytics.inventory_registration.source_table}</code> · Tarifa almacenamiento: {usd(analytics.inventory_registration.holding_cost_rate)} / u.
              </p>
              <span>Stock inicial: {number(data.summary.initial_inventory_total, 0)} u.</span>
            </section>
          )}

          <section className="resource-tabs" role="tablist" aria-label="Vistas de inventario">
            <button type="button" role="tab" aria-selected={activeTab === "balance"} className={activeTab === "balance" ? "active" : ""} onClick={() => setActiveTab("balance")}><Archive size={16} />Balance y flujo</button>
            <button type="button" role="tab" aria-selected={activeTab === "forecast"} className={activeTab === "forecast" ? "active" : ""} onClick={() => setActiveTab("forecast")}><TrendingUp size={16} />Pronóstico (Forecast)</button>
            <button type="button" role="tab" aria-selected={activeTab === "deficiencies"} className={activeTab === "deficiencies" ? "active" : ""} onClick={() => setActiveTab("deficiencies")}><TrendingDown size={16} />Stockout vs. Overstock</button>
          </section>

          {activeTab === "balance" && (
            <>
              <section className="resource-metric-grid inventory-metrics">
                <InventoryMetric icon={<Archive size={19} />} label="Inventario al terminar el plan" value={number(data.summary.final_inventory_total)} detail={`${data.summary.products_without_final_stock} productos cierran en cero`} />
                <InventoryMetric icon={<PackageCheck size={19} />} label="Mayor inventario al cierre" value={number(data.summary.peak_total_inventory)} detail={data.summary.peak_inventory_period ? `Periodo ${data.summary.peak_inventory_period}` : "Sin periodos"} />
                <InventoryMetric icon={<DollarSign size={19} />} label="Costo de almacenamiento" value={usd(data.summary.total_holding_cost)} detail="Suma de todos los periodos" />
                <InventoryMetric icon={<Scale size={19} />} label="Diferencia en el balance" value={number(data.summary.max_abs_balance_variance, 8)} detail="Valor máximo; debe ser cercano a cero" />
              </section>

              <section className="planning-grid inventory-overview-grid">
                <article className="planning-panel">
                  <div className="planning-heading"><div><p className="eyebrow">Horizonte completo</p><h2>Producción, salidas e inventario final</h2></div><span>{data.summary.period_count} periodos</span></div>
                  <p className="inventory-reading-help">Las barras muestran lo producido y vendido en cada periodo. La línea indica lo que queda almacenado al terminarlo.</p>
                  <div className="inventory-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart data={overviewChart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" />
                        <XAxis dataKey="period" tick={{ fontSize: 12 }} />
                        <YAxis tick={{ fontSize: 12 }} />
                        <Tooltip formatter={(value) => number(value as number)} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar dataKey="production" name="Producción" fill="#0f62fe" />
                        <Bar dataKey="contract" name="Contrato" stackId="outflow" fill="#4f46e5" />
                        <Bar dataKey="optional" name="Sin contrato" stackId="outflow" fill="#0d9488" />
                        <Line type="monotone" dataKey="inventory" name="Inventario final" stroke="#d97706" strokeWidth={2.2} dot={{ r: 3 }} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                </article>

                <article className="planning-panel inventory-balance-card">
                  <div className="planning-heading"><div><p className="eyebrow">Balance acumulado</p><h2>Entradas y salidas</h2></div><span>Plan seleccionado</span></div>
                  <div className="inventory-balance-list">
                    <div><span>Inventario inicial</span><strong>+{number(data.summary.initial_inventory_total)}</strong></div>
                    <div><span>Producción total</span><strong>+{number(data.summary.total_production)}</strong></div>
                    <div><span>Demanda contractual</span><strong>−{number(data.summary.total_contract_demand)}</strong></div>
                    <div><span>Ventas no contractuales</span><strong>−{number(data.summary.total_non_contract_sales)}</strong></div>
                    <div className="inventory-balance-total"><span>Inventario final</span><strong>{number(data.summary.final_inventory_total)}</strong></div>
                  </div>
                  <p className="inventory-balance-note">Inventario inicial + producción − ventas = inventario al terminar el plan. El costo se calcula sobre lo almacenado al final de cada periodo.</p>
                </article>
              </section>

              <section className="planning-panel inventory-products-panel">
                <div className="planning-heading"><div><p className="eyebrow">Resumen por producto</p><h2>Inventario y costo por producto</h2></div><span>{data.products.length} productos</span></div>
                <p className="inventory-reading-help">Selecciona un producto para consultar su evolución y el detalle de cada periodo.</p>
                <div className="inventory-product-grid">
                  {data.product_summaries.map((product) => (
                    <button type="button" className={selectedProduct === product.product_code ? "selected" : ""} aria-pressed={selectedProduct === product.product_code} key={product.product_code} onClick={() => setSelectedProduct(product.product_code)}>
                      <span className="inventory-product-code">{product.product_code}</span>
                      <div><small>Inventario final</small><strong>{number(product.final_inventory)}</strong><p>Máximo {number(product.peak_inventory)} · Costo {usd(product.holding_cost)}</p></div>
                      <span className={`inventory-status ${product.status}`}>{statusLabels[product.status]}</span>
                    </button>
                  ))}
                </div>
              </section>

              <section className="planning-panel inventory-product-detail">
                <div className="planning-heading"><div><p className="eyebrow">Detalle del producto</p><h2>Producto {selectedProduct}</h2></div><label>Producto<select value={selectedProduct} onChange={(event) => setSelectedProduct(event.target.value)}>{data.products.map((product) => <option value={product} key={product}>{product}</option>)}</select></label></div>
                {productSummary && <div className="machine-planning-summary inventory-product-summary"><article><small>Inventario inicial</small><strong>{number(productSummary.initial_inventory)}</strong></article><article><small>Producción total</small><strong>{number(productSummary.total_production)}</strong></article><article><small>Salidas totales</small><strong>{number(productSummary.total_outflow)}</strong></article><article><small>Inventario final</small><strong>{number(productSummary.final_inventory)}</strong></article><article><small>Costo acumulado</small><strong>{usd(productSummary.holding_cost)}</strong></article></div>}
                <p className="inventory-reading-help">Para este producto, las barras muestran producción y ventas; las líneas comparan el inventario al inicio y al final de cada periodo.</p>
                <div className="inventory-product-chart"><ResponsiveContainer width="100%" height="100%"><ComposedChart data={productChart}><CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" /><XAxis dataKey="period" tick={{ fontSize: 12 }} /><YAxis tick={{ fontSize: 12 }} /><Tooltip formatter={(value) => number(value as number)} /><Legend wrapperStyle={{ fontSize: 12 }} /><Bar dataKey="production" name="Producción" fill="#0f62fe" /><Bar dataKey="outflow" name="Salida total" fill="#0d9488" /><Line type="monotone" dataKey="opening" name="Inventario inicial" stroke="#4f46e5" strokeWidth={2} /><Line type="monotone" dataKey="ending" name="Inventario final" stroke="#d97706" strokeWidth={2} /></ComposedChart></ResponsiveContainer></div>
                <div className="resource-table inventory-detail-table"><table><thead><tr><th scope="col">Periodo</th><th scope="col">Inventario inicial</th><th scope="col">Producción</th><th scope="col">Disponible</th><th scope="col">Contrato</th><th scope="col">Sin contrato</th><th scope="col">Inventario final</th><th scope="col">Costo</th><th scope="col">Estado</th></tr></thead><tbody>{productRows.map((row) => <tr key={row.period}><td>{row.period}</td><td>{number(row.opening_inventory)}</td><td>{number(row.production)}</td><td>{number(row.available_inventory)}</td><td>{number(row.contract_demand)}</td><td>{number(row.non_contract_sales)}</td><td><strong>{number(row.ending_inventory)}</strong></td><td>{usd(row.holding_cost)}</td><td><span className={`inventory-status ${row.status}`}>{statusLabels[row.status]}</span></td></tr>)}</tbody></table></div>
              </section>

              <section className="planning-panel inventory-all-rows">
                <div className="planning-heading"><div><p className="eyebrow">Revisión del balance</p><h2>Producto y periodo</h2></div><label>Periodo<select value={selectedPeriod} onChange={(event) => setSelectedPeriod(event.target.value)}><option value="all">Todos</option>{data.periods.map((period) => <option value={period} key={period}>Periodo {period}</option>)}</select></label></div>
                <div className="resource-table inventory-detail-table"><table><thead><tr><th scope="col">Producto</th><th scope="col">Periodo</th><th scope="col">Inicial</th><th scope="col">Producción</th><th scope="col">Salida total</th><th scope="col">Final</th><th scope="col">Desviación</th><th scope="col">Estado</th></tr></thead><tbody>{visibleRows.map((row) => <tr key={`${row.product_code}-${row.period}`}><td><span className="table-code">{row.product_code}</span></td><td>{row.period}</td><td>{number(row.opening_inventory)}</td><td>{number(row.production)}</td><td>{number(row.total_outflow)}</td><td>{number(row.ending_inventory)}</td><td>{number(row.balance_variance, 8)}</td><td><span className={`inventory-status ${row.status}`}>{statusLabels[row.status]}</span></td></tr>)}</tbody></table></div>
              </section>
            </>
          )}

          {activeTab === "forecast" && analytics && (
            <>
              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Selección y calibración de Forecast</p><h2>¿Qué pronóstico usar para la demanda?</h2></div><span>4 modelos evaluados</span></div>
                <div className="scenario-inputs">
                  <label>Método de pronóstico
                    <select value={method} onChange={(e) => setMethod(e.target.value as "holt" | "ses" | "sma" | "expected_scenarios")}>
                      <option value="holt">Holt (Suavizamiento Doble con tendencia)</option>
                      <option value="ses">SES (Suavizamiento Exponencial Simple)</option>
                      <option value="sma">SMA (Media Móvil Simple)</option>
                      <option value="expected_scenarios">Demanda Esperada (6 Escenarios)</option>
                    </select>
                  </label>
                  <label>Serie a graficar
                    <select value={forecastProductFilter} onChange={(e) => setForecastProductFilter(e.target.value)}>
                      <option value="all">Demanda agregada total</option>
                      {data.products.map((p) => <option key={p} value={p}>Producto {p}</option>)}
                    </select>
                  </label>
                  <label>Nivel α (0.05–0.95)<input type="number" min="0.05" max="0.95" step="0.05" value={alpha} onChange={(e) => setAlpha(e.target.value)} /></label>
                  <label>Tendencia β (0.05–0.95)<input type="number" min="0.05" max="0.95" step="0.05" value={beta} onChange={(e) => setBeta(e.target.value)} /></label>
                  <label>Horizonte futuro (meses)<input type="number" min="1" max="6" step="1" value={horizon} onChange={(e) => setHorizon(e.target.value)} /></label>
                </div>
                <button type="button" className="optimization-run-button" disabled={analyticsLoading} onClick={() => loadAnalytics(data.selected_run.id)}>
                  {analyticsLoading ? <RefreshCw size={16} className="is-spinning" /> : <TrendingUp size={16} />}
                  Recalcular Forecast y Proyección
                </button>
              </section>

              <section className="forecast-card" style={{ marginTop: 14 }}>
                <p className="eyebrow">Criterio de selección científica</p>
                <h2 style={{ margin: "6px 0" }}>Recomendado: {analytics.forecast.recommended_method_label}</h2>
                <p style={{ margin: 0, color: "#4b5f79" }}>{analytics.forecast.recommended_rationale}</p>
                <p style={{ margin: "8px 0 0", fontSize: 13, color: "#4b5f79" }}>
                  Precisión histórica del pronóstico contractual del Excel (<code>Contract_Forecast</code> vs demanda escenario {data.selected_run.scenario}):{" "}
                  <strong>MAE {number(analytics.forecast.contract_forecast_accuracy.mae)} · MAPE {percent(analytics.forecast.contract_forecast_accuracy.mape_pct)}</strong>.
                </p>
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Histórico (P1–P12) + Proyección futura</p><h2>Demanda real vs. Forecast ({forecastProductFilter === "all" ? "Total planta" : `Producto ${forecastProductFilter}`})</h2></div><span>{analytics.forecast.selected_method_label}</span></div>
                <div className="inventory-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={activeForecastSeries}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(val) => number(val as number)} />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="actual" name="Demanda del escenario" fill="#0f62fe" radius={[4, 4, 0, 0]} />
                      <Line type="monotone" dataKey="forecast" name="Pronóstico (Forecast)" stroke="#0d9488" strokeWidth={2.6} dot={{ r: 3 }} />
                      {forecastProductFilter === "all" && (
                        <>
                          <Line type="monotone" dataKey="upper_90" name="Banda sup. 90%" stroke="#94a3b8" strokeDasharray="4 4" dot={false} />
                          <Line type="monotone" dataKey="lower_90" name="Banda inf. 90%" stroke="#94a3b8" strokeDasharray="4 4" dot={false} />
                        </>
                      )}
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Comparativa de precisión</p><h2>Error de modelos (MAE, RMSE, MAPE y Sesgo)</h2></div><span>Menor error = mejor ajuste</span></div>
                <div className="resource-table" style={{ marginTop: 12 }}>
                  <table>
                    <thead><tr><th scope="col">Modelo de Forecast</th><th scope="col">MAE</th><th scope="col">RMSE</th><th scope="col">MAPE %</th><th scope="col">Sesgo (Bias)</th><th scope="col">Proyección P13</th><th scope="col">Estado</th></tr></thead>
                    <tbody>
                      {analytics.forecast.model_comparison.map((m) => (
                        <tr key={m.method}>
                          <td><strong>{m.label}</strong></td>
                          <td>{number(m.mae)}</td>
                          <td>{number(m.rmse)}</td>
                          <td>{percent(m.mape_pct)}</td>
                          <td>{number(m.bias)}</td>
                          <td><strong>{number(m.next_period_forecast, 0)}</strong></td>
                          <td>{m.is_recommended ? <span className="delta-pill positive">Recomendado</span> : "Alternativo"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Proyección por cable</p><h2>Forecast individual (A–E)</h2></div><span>{analytics.forecast.product_forecasts.length} productos</span></div>
                <div className="resource-table" style={{ marginTop: 12 }}>
                  <table>
                    <thead><tr><th scope="col">Producto</th><th scope="col">Demanda 12M</th><th scope="col">Tendencia</th><th scope="col">MAE</th><th scope="col">MAPE %</th><th scope="col">Próximo mes (P13)</th><th scope="col">Proyección horizonte</th></tr></thead>
                    <tbody>
                      {analytics.forecast.product_forecasts.map((p) => (
                        <tr key={p.product_code}>
                          <td><span className="table-code">{p.product_code}</span></td>
                          <td>{number(p.total_demand, 0)}</td>
                          <td><span className={`risk-badge ${p.trend_direction === "creciente" ? "low" : p.trend_direction === "decreciente" ? "elevated" : "moderate"}`}>{p.trend_direction}</span></td>
                          <td>{number(p.mae)}</td>
                          <td>{percent(p.mape_pct)}</td>
                          <td><strong>{number(p.next_period_forecast, 0)}</strong></td>
                          <td>{number(p.horizon_total_forecast, 0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {activeTab === "deficiencies" && analytics && (
            <>
              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Umbral de sobreinventario</p><h2>Parámetro de cobertura objetivo</h2></div><span>Stockout vs. Overstock</span></div>
                <div className="scenario-inputs" style={{ maxWidth: 480 }}>
                  <label>
                    Cobertura máxima objetivo (múltiplo demanda mes siguiente)
                    <input type="number" min="0.5" max="4" step="0.25" value={coverageRatio} onChange={(e) => setCoverageRatio(e.target.value)} />
                  </label>
                </div>
                <button type="button" className="optimization-run-button" disabled={analyticsLoading} onClick={() => loadAnalytics(data.selected_run.id)}>
                  Recalcular Stockout y Overstock
                </button>
              </section>

              <section className="resource-metric-grid">
                <InventoryMetric icon={<AlertTriangle size={19} />} label="Stockout (Demanda no atendida)" value={`${number(analytics.stockout.summary.total_unmet_units, 0)} u.`} detail={`${number(analytics.stockout.summary.profitable_unmet_units, 0)} rentables · ${analytics.stockout.summary.stockout_events_count} eventos`} />
                <InventoryMetric icon={<DollarSign size={19} />} label="Costo de oportunidad (Stockout)" value={usd(analytics.stockout.summary.total_opportunity_cost_usd)} detail={`Ingreso bruto perdido ${usd(analytics.stockout.summary.lost_revenue_usd)}`} />
                <InventoryMetric icon={<Archive size={19} />} label="Overstock (> umbral cobertura)" value={`${number(analytics.overstock.summary.total_overstock_units, 0)} u.`} detail={`${analytics.overstock.summary.overstock_product_periods} cierres con exceso`} />
                <InventoryMetric icon={<Scale size={19} />} label="Impacto Overstock (Capital + Mant.)" value={usd(analytics.overstock.summary.total_overstock_impact_usd)} detail={`Capital ${usd(analytics.overstock.summary.immobilized_capital_usd)} + almac. ${usd(analytics.overstock.summary.excess_holding_cost_usd)}`} />
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Comparativa económica por producto</p><h2>Costo de Oportunidad (Stockout) vs. Capital en Overstock</h2></div><span>USD</span></div>
                <div className="inventory-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.product_comparison}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" />
                      <XAxis dataKey="product_code" tick={{ fontSize: 12 }} />
                      <YAxis tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(val) => usd(val as number)} />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="stockout_opportunity_cost" name="Costo oportunidad Stockout (USD)" fill="#e11d48" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="overstock_immobilized_capital" name="Capital inmovilizado Overstock (USD)" fill="#d97706" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Detalle de quiebres / rechazos</p><h2>Stockout y costos de oportunidad por producto y mercado</h2></div><span>{analytics.stockout.details.length} casos</span></div>
                <div className="resource-table inventory-detail-table" style={{ marginTop: 12 }}>
                  <table>
                    <thead><tr><th scope="col">Periodo</th><th scope="col">Producto</th><th scope="col">Mercado</th><th scope="col">Disponible</th><th scope="col">Aceptado</th><th scope="col">No atendido</th><th scope="col">Margen u.</th><th scope="col">Costo oportunidad</th><th scope="col">Causa</th></tr></thead>
                    <tbody>
                      {analytics.stockout.details.length ? analytics.stockout.details.map((s) => (
                        <tr key={`${s.product_code}-${s.market_code}-${s.period}`}>
                          <td>P{s.period}</td>
                          <td><span className="table-code">{s.product_code}</span></td>
                          <td>{s.market_code}</td>
                          <td>{number(s.available_demand, 0)}</td>
                          <td>{number(s.accepted_sales, 0)}</td>
                          <td><strong>{number(s.unmet_demand, 0)}</strong></td>
                          <td>{usd(s.unit_margin)}</td>
                          <td><strong>{usd(s.opportunity_cost)}</strong></td>
                          <td style={{ whiteSpace: "normal", minWidth: 200 }}>{s.reason}</td>
                        </tr>
                      )) : <tr><td colSpan={9}>No se registraron demandas no atendidas en este plan.</td></tr>}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Rotación y remanentes</p><h2>Análisis de Overstock por producto</h2></div><span>Cobertura &gt; {analytics.overstock.coverage_ratio}×</span></div>
                <div className="resource-table" style={{ marginTop: 12 }}>
                  <table>
                    <thead><tr><th scope="col">Producto</th><th scope="col">Stock promedio</th><th scope="col">Salidas 12M</th><th scope="col">Rotación</th><th scope="col">Unidades Overstock</th><th scope="col">Capital inmovilizado</th><th scope="col">Exceso almacenamiento</th></tr></thead>
                    <tbody>
                      {analytics.overstock.by_product.map((row) => (
                        <tr key={row.product_code}>
                          <td><span className="table-code">{row.product_code}</span></td>
                          <td>{number(row.avg_inventory, 0)}</td>
                          <td>{number(row.total_outflow, 0)}</td>
                          <td>{row.turnover_ratio !== null ? `${number(row.turnover_ratio)}×` : "Sin stock medio"}</td>
                          <td>{number(row.overstock_units, 0)}</td>
                          <td>{usd(row.immobilized_capital)}</td>
                          <td>{usd(row.excess_holding_cost)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          <section className="data-caveat inventory-caveat" style={{ marginTop: 14 }}>
            <AlertTriangle size={18} />
            <div>
              <strong>Inventario planificado, no registro físico de almacén</strong>
              <p>Estos valores pertenecen al escenario optimizado. El modelo registra el inventario inicial del Excel y su balance mensual exacto; los métodos de forecast y umbrales de cobertura son herramientas analíticas complementarias. {data.assumptions.zero_inventory_note}</p>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function InventoryMetric({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: string; detail: string }) {
  return <article><span className="resource-metric-icon inventory">{icon}</span><div><small>{label}</small><strong>{value}</strong><p>{detail}</p></div></article>;
}
