"use client";

import { ModuleRecovery } from "./ModuleRecovery";
import { authenticatedFetch } from "../lib/api";
import { useAuth } from "../lib/auth-context";
import { CHANGEOVER_TIME_IMPROVED, MAINTENANCE_PROFILES, SETUP_COST_PER_LOT } from "../lib/operational-assumptions";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BadgeDollarSign,
  CheckCircle2,
  Database,
  Factory,
  Gauge,
  Layers3,
  Play,
  RefreshCw,
  Scale,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { projectUnits, quantityLabels, timeLabels, type ProjectUnits } from "../lib/project-units";
import { RunExplanation } from "./RunExplanation";

import type {
  MaintenanceMode,
  OptimizationNumeric,
  OptimizationRunDetail,
  ProductionOptimizationOverview,
} from "../lib/production-optimization-types";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

function numeric(value: OptimizationNumeric | null | undefined) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function number(value: OptimizationNumeric | null | undefined, digits = 2) {
  return numeric(value).toLocaleString("es-PE", { maximumFractionDigits: digits });
}

function usd(value: OptimizationNumeric | null | undefined) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(numeric(value));
}

function percent(value: OptimizationNumeric | null | undefined) {
  return `${number(value, 2)}%`;
}

function date(value: string) {
  return new Date(value).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

function termKey(term: { contract_code: string; flexibility: OptimizationNumeric }) {
  return `${term.contract_code}:${String(term.flexibility)}`;
}

export function ProductionOptimizationModule({ onNavigate }: { onNavigate?: (id: string) => void } = {}) {
  const canEdit = useAuth().user?.role === "admin";
  const [overview, setOverview] = useState<ProductionOptimizationOverview | null>(null);
  const [run, setRun] = useState<OptimizationRunDetail | null>(null);
  const [reference, setReference] = useState<OptimizationRunDetail | null>(null);
  const [referenceError, setReferenceError] = useState<string | null>(null);
  const [startingReference, setStartingReference] = useState(false);
  const [scenario, setScenario] = useState(1);
  const [selectedTerm, setSelectedTerm] = useState("");
  const [enforceMinLot, setEnforceMinLot] = useState(true);
  const [minLotMultiplierPct, setMinLotMultiplierPct] = useState("100");
  const [maintenanceMode, setMaintenanceMode] = useState<MaintenanceMode>("predictive");
  const [downtimePct, setDowntimePct] = useState("0");
  const [maintenanceCostPerMachine, setMaintenanceCostPerMachine] = useState("0");
  const [changeoverTimePerLot, setChangeoverTimePerLot] = useState(String(CHANGEOVER_TIME_IMPROVED));
  const [setupCostPerLot, setSetupCostPerLot] = useState(String(SETUP_COST_PER_LOT));
  const [stockoutPenalty, setStockoutPenalty] = useState("0");
  const [minOptionalService, setMinOptionalService] = useState("0");
  const [isLoading, setIsLoading] = useState(true);
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRun = useCallback(async (runId: string) => {
    const response = await authenticatedFetch(`${apiBaseUrl}/production-optimization/runs/${runId}`, { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail ?? "No se pudo consultar la optimización.");
    const detail = payload as OptimizationRunDetail;
    setRun(detail);
    return detail;
  }, []);

  const loadOverview = useCallback(async () => {
    setIsLoading(true);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/production-optimization/overview`, { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo abrir el optimizador.");
      const data = payload as ProductionOptimizationOverview;
      setOverview(data);
      setScenario((current) => data.scenarios.some((item) => item.scenario === current) ? current : data.scenarios[0]?.scenario ?? 1);
      setSelectedTerm((current) => data.contract_terms.some((item) => termKey(item) === current) ? current : data.contract_terms[0] ? termKey(data.contract_terms[0]) : "");
      const preferredRun = data.recent_runs.find((item) => item.status === "succeeded" && item.result_summary.plan_type !== "contract_only") ?? data.recent_runs.find((item) => item.result_summary.plan_type !== "contract_only");
      if (preferredRun && (!run || run.id !== preferredRun.id)) await loadRun(preferredRun.id);
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "No se pudo abrir el optimizador.");
    } finally {
      setIsLoading(false);
    }
  }, [loadRun, run]);

  useEffect(() => { loadOverview(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!run || !["queued", "running"].includes(run.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const updated = await loadRun(run.id);
        if (!["queued", "running"].includes(updated.status)) {
          const response = await authenticatedFetch(`${apiBaseUrl}/production-optimization/overview`, { cache: "no-store" });
          if (response.ok) setOverview(await response.json());
        }
      } catch (pollError) {
        setError(pollError instanceof Error ? pollError.message : "No se pudo actualizar la ejecución.");
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [loadRun, run]);

  useEffect(() => {
    let cancelled = false;
    setReference(null);
    setReferenceError(null);
    if (!run || run.input_snapshot.plan_type === "contract_only") return;
    const saved = overview?.recent_runs.find((item) => item.result_summary.reference_for_run_id === run.id);
    if (saved) {
      authenticatedFetch(`${apiBaseUrl}/production-optimization/runs/${saved.id}`, { cache: "no-store" })
        .then(async (response) => { if (!response.ok) throw new Error("No se pudo recuperar la referencia."); return response.json() as Promise<OptimizationRunDetail>; })
        .then((data) => { if (!cancelled) setReference(data); })
        .catch(() => { if (!cancelled) setReferenceError("No se pudo recuperar la referencia."); });
    }
    return () => { cancelled = true; };
  }, [run?.id, overview?.recent_runs]);

  useEffect(() => {
    if (!reference || !["queued", "running"].includes(reference.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const response = await authenticatedFetch(`${apiBaseUrl}/production-optimization/runs/${reference.id}`, { cache: "no-store" });
        if (!response.ok) throw new Error("No se pudo consultar la referencia.");
        const updated = await response.json() as OptimizationRunDetail;
        setReference((current) => current?.id === updated.id ? updated : current);
      } catch (err) { setReferenceError(err instanceof Error ? err.message : "No se pudo consultar la referencia."); }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [reference?.id, reference?.status]);

  const startReference = async () => {
    if (!run) return;
    setStartingReference(true);
    setReferenceError(null);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/production-optimization/runs/${run.id}/reference`, { method: "POST" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo iniciar la referencia.");
      setReference(payload as OptimizationRunDetail);
    } catch (err) { setReferenceError(err instanceof Error ? err.message : "No se pudo iniciar la referencia."); }
    finally { setStartingReference(false); }
  };

  const startOptimization = async () => {
    const term = overview?.contract_terms.find((item) => termKey(item) === selectedTerm);
    if (!term) return;
    setIsStarting(true);
    setError(null);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/production-optimization/runs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenario,
          contract_code: term.contract_code,
          flexibility: term.flexibility,
          objective_mode: "maximize_margin",
          validate_schedule: true,
          enforce_min_lot: enforceMinLot,
          min_lot_multiplier: Math.max(0, Math.min(5, (Number(minLotMultiplierPct) || 100) / 100)),
          maintenance_mode: maintenanceMode,
          downtime_pct: Math.max(0, Math.min(60, Number(downtimePct) || 0)),
          maintenance_cost_per_machine: Math.max(0, Number(maintenanceCostPerMachine) || 0),
          changeover_time_per_lot: Math.max(0, Number(changeoverTimePerLot) || 0),
          setup_cost_per_lot: Math.max(0, Number(setupCostPerLot) || 0),
          stockout_penalty: Math.max(0, Math.min(10000, Number(stockoutPenalty) || 0)),
          min_optional_service_pct: Math.max(0, Math.min(100, Number(minOptionalService) || 0)),
        }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo iniciar la optimización.");
      setRun(payload as OptimizationRunDetail);
    } catch (startError) {
      setError(startError instanceof Error ? startError.message : "No se pudo iniciar la optimización.");
    } finally {
      setIsStarting(false);
    }
  };

  const periods = useMemo(() => {
    if (!run?.product_plans.length) return [];
    const grouped = new Map<number, { period: number; production: number; contract: number; optional: number; inventory: number }>();
    run.product_plans.forEach((item) => {
      const row = grouped.get(item.period) ?? { period: item.period, production: 0, contract: 0, optional: 0, inventory: 0 };
      row.production += numeric(item.production);
      row.contract += numeric(item.contract_demand);
      row.optional += numeric(item.non_contract_sales);
      row.inventory += numeric(item.ending_inventory);
      grouped.set(item.period, row);
    });
    return Array.from(grouped.values()).sort((a, b) => a.period - b.period);
  }, [run]);

  const bottlenecks = useMemo(() => {
    if (!run) return [];
    return [...run.machine_plans].sort((a, b) => numeric(b.utilization_pct) - numeric(a.utilization_pct)).slice(0, 12);
  }, [run]);

  const summary = run?.result_summary ?? {};
  const isWorking = run && ["queued", "running"].includes(run.status);
  const runObjectiveLabel = "Maximización de margen";
  const savedUnits = run?.input_snapshot.units as ProjectUnits | undefined;
  const hasCurrentUnits = savedUnits?.time_unit === projectUnits.time_unit && savedUnits?.quantity_unit === projectUnits.quantity_unit;

  return (
    <div className="module-view optimization-module-view">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">Módulo 05</p>
          <div className="module-title-row"><span><Sparkles size={23} /></span><h1>Optimización de producción</h1></div>
          <p>Calcula cuánto producir para cumplir el 100 % de contratos y maximizar el margen operativo modelado bajo restricciones de capacidad, lotes e inventario.</p>
        </div>
        <span className="module-status available"><span className="connection-dot" />Operativo · Maximizar margen</span>
      </section>

      {!canEdit && <section className="data-caveat"><div><strong>Acceso de consulta</strong><p>Solo un administrador puede iniciar optimizaciones o referencias.</p></div></section>}
      {overview && (
        <section className="active-source-strip">
          <Database size={17} />
          <div><small>Archivo activo</small><strong>{overview.dataset.original_filename}</strong></div>
          <span>{overview.dataset.version}</span>
          <span>Modelo {overview.assumptions.model_type}</span>
          <button type="button" onClick={loadOverview} disabled={isLoading} aria-label="Actualizar módulo">
            <RefreshCw size={16} className={isLoading ? "is-spinning" : ""} />
          </button>
        </section>
      )}

      {error && <section className="resource-state error"><AlertTriangle size={24} /><div><strong>No se pudo completar la operación</strong><p>{error}</p></div><button type="button" onClick={loadOverview}>Reintentar</button></section>}
      {error && <ModuleRecovery needsPlan={false} />}
      {isLoading && !overview && <section className="resource-state"><RefreshCw className="is-spinning" size={24} /><div><strong>Cargando optimizador</strong><p>Consultando escenarios, contratos y ejecuciones guardadas.</p></div></section>}

      {overview && (
        <>
          <section className="optimization-config">
            <div className="optimization-config-copy">
              <p className="eyebrow">Paso 1 · Elige las condiciones del modelo</p>
              <h2>Prepara tu plan de producción</h2>
              <p>El modelo optimiza producción, inventario, ventas opcionales y uso de máquinas. Con parámetros predeterminados ejecuta la referencia canónica del proyecto.</p>
              <div className="optimization-rules">
                <span><CheckCircle2 size={14} />Cumplir contratos</span>
                <span><TrendingUp size={14} />Maximizar margen</span>
                <span><Layers3 size={14} />Cantidad mínima (L_p)</span>
              </div>
            </div>
            <div className="optimization-controls">
              <label>
                Escenario de demanda
                <select value={scenario} onChange={(event) => setScenario(Number(event.target.value))}>
                  {overview.scenarios.map((item) => (
                    <option value={item.scenario} key={item.scenario}>
                      Escenario {item.scenario} · prob. {percent(numeric(item.normalized_probability) * 100)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Condición del contrato
                <select value={selectedTerm} onChange={(event) => setSelectedTerm(event.target.value)}>
                  {overview.contract_terms.map((item) => (
                    <option value={termKey(item)} key={termKey(item)}>
                      {item.contract_code} · flex. {percent(numeric(item.flexibility) * 100)} · desc. {percent(numeric(item.discount) * 100)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Cantidad mínima de producción (% de L_p)
                <select
                  value={enforceMinLot ? minLotMultiplierPct : "off"}
                  onChange={(event) => {
                    if (event.target.value === "off") {
                      setEnforceMinLot(false);
                    } else {
                      setEnforceMinLot(true);
                      setMinLotMultiplierPct(event.target.value);
                    }
                  }}
                >
                  <option value="100">Respetar lote mínimo L_p (100 %)</option>
                  <option value="125">Lote mínimo exigente (125 %)</option>
                  <option value="150">Lote mínimo ampliado (150 %)</option>
                  <option value="50">Lote mínimo flexible (50 %)</option>
                  <option value="off">Sin restricción de lote mínimo</option>
                </select>
              </label>

              <details className="opt-advanced-panel">
                <summary>Parámetros de operación y ventas opcionales</summary>
                <div className="opt-advanced-grid">
                  <label>
                    Estrategia de mantenimiento
                    <select value={maintenanceMode} onChange={(e) => setMaintenanceMode(e.target.value as MaintenanceMode)}>
                      <option value="none">Sin ajuste base (Excel puro)</option>
                      <option value="corrective">Correctivo ({MAINTENANCE_PROFILES.corrective.downtime_pct} % paradas · ${MAINTENANCE_PROFILES.corrective.cost_per_machine}/máq)</option>
                      <option value="preventive">Preventivo ({MAINTENANCE_PROFILES.preventive.downtime_pct} % paradas · ${MAINTENANCE_PROFILES.preventive.cost_per_machine}/máq)</option>
                      <option value="predictive">Predictivo ({MAINTENANCE_PROFILES.predictive.downtime_pct} % paradas · ${MAINTENANCE_PROFILES.predictive.cost_per_machine}/máq)</option>
                    </select>
                  </label>
                  <label>
                    Downtime personalizado (%)
                    <input type="number" min="0" max="60" step="0.5" value={downtimePct} onChange={(e) => setDowntimePct(e.target.value)} />
                  </label>
                  <label>
                    Costo mant. / máquina (USD)
                    <input type="number" min="0" step="50" value={maintenanceCostPerMachine} onChange={(e) => setMaintenanceCostPerMachine(e.target.value)} />
                  </label>
                  <label>
                    Tiempo por cambio de formato (s)
                    <input type="number" min="0" step="100" value={changeoverTimePerLot} onChange={(e) => setChangeoverTimePerLot(e.target.value)} />
                  </label>
                  <label>
                    Costo por cambio de formato (USD)
                    <input type="number" min="0" step="10" value={setupCostPerLot} onChange={(e) => setSetupCostPerLot(e.target.value)} />
                  </label>
                  <label>Penalización por demanda opcional sin atender (USD/m)<input type="number" min="0" max="10000" step="0.01" value={stockoutPenalty} onChange={(e) => setStockoutPenalty(e.target.value)} /></label>
                  <label>Servicio mínimo global de demanda opcional (%)<input type="number" min="0" max="100" step="0.1" value={minOptionalService} onChange={(e) => setMinOptionalService(e.target.value)} /></label>
                </div>
              </details>

              <button type="button" className="optimization-run-button" onClick={startOptimization} disabled={!canEdit || isStarting || Boolean(isWorking)}>
                {isStarting || isWorking ? <RefreshCw size={17} className="is-spinning" /> : <Play size={17} fill="currentColor" />}
                {isWorking ? "Optimizando…" : "Ejecutar optimización"}
              </button>
              <p className="optimization-control-help">
                El plan debe cubrir los contratos y terminar cada mes dentro de 210 h con las condiciones operativas seleccionadas.
              </p>
            </div>
          </section>

          {run && (
            <>
              <div className="optimization-step-heading">
                <span>Paso 2 · {runObjectiveLabel}</span>
                <h2>Resultado del plan seleccionado</h2>
                <p>Los resultados corresponden a la ejecución guardada, aunque cambies las condiciones de arriba.</p>
              </div>
              <div role="status"><RunStatus run={run} /></div>
              <p className="optimization-run-context">
                Escenario {run.scenario} · Contrato {run.contract_code} · Flexibilidad {percent(numeric(run.flexibility) * 100)}
                {summary.maintenance_mode && summary.maintenance_mode !== "none" ? ` · Mantenimiento ${String(summary.maintenance_mode)}` : ""}
              </p>
            </>
          )}
          {run && (
            <p className="project-units-indicator">
              {hasCurrentUnits ? "Unidades de la corrida" : "Registro original de unidades"}:{" "}
              {savedUnits
                ? `${savedUnits.currency} · ${quantityLabels[savedUnits.quantity_unit] ?? "Sin confirmar"} · ${timeLabels[savedUnits.time_unit] ?? "Sin confirmar"}`
                : "sin registro"}.
              {!hasCurrentUnits && " La vista aplica las unidades vigentes del proyecto."}
            </p>
          )}
          {run?.status === "succeeded" && run.input_snapshot.capacity_policy !== "first_period_constant_per_machine" && (
            <section className="data-caveat">
              <AlertTriangle size={18} />
              <div>
                <strong>Corrida anterior</strong>
                <p>Esta ejecución no registra la política actual de capacidad constante. Vuelve a optimizar para aplicar la regla vigente.</p>
              </div>
            </section>
          )}

          {run?.status === "succeeded" && (
            <>
              <section className="resource-metric-grid optimization-metrics">
                <OptimizationMetric icon={<BadgeDollarSign size={19} />} label="Margen previsto del plan" value={usd(summary.modeled_margin)} detail={`Ingresos ${usd(summary.total_revenue)} · Costos ${usd(summary.total_cost)}`} />
                <OptimizationMetric icon={<Factory size={19} />} label="Producción total (m)" value={number(summary.total_production, 0)} detail={`${number(summary.contract_demand_fulfilled, 0)} m contractuales`} />
                <OptimizationMetric icon={<TrendingUp size={19} />} label="Demanda sin contrato atendida" value={percent(summary.non_contract_service_rate_pct)} detail={`${number(summary.non_contract_sales_accepted, 0)} de ${number(summary.non_contract_demand_available, 0)}`} />
                <OptimizationMetric icon={<Gauge size={19} />} label="Máxima utilización" value={percent(summary.max_machine_utilization_pct)} detail={`${number(summary.active_lots_count ?? 0, 0)} lotes activos`} />
              </section>

              {run.input_snapshot.plan_type !== "contract_only" && (
                <section className="optimization-panel">
                  <div className="optimization-panel-heading">
                    <div><p className="eyebrow">Comparación simulada y valor comercial</p><h2>Plan de referencia y demostración Antes vs. Ahora</h2></div>
                  </div>
                  <p>
                    Compara contra una referencia de solo contratos o abre el simulador completo <strong>Antes (Presente) vs. Ahora (OptiFactory)</strong>
                    {" "}y el análisis estocástico en 6 escenarios.
                  </p>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", marginTop: 10 }}>
                    <button type="button" className="optimization-run-button" onClick={startReference} disabled={!canEdit || startingReference || Boolean(reference && ["queued", "running"].includes(reference.status))}>
                      {startingReference ? "Iniciando…" : "Calcular referencia (Solo contratos)"}
                    </button>
                    {onNavigate && (
                      <button type="button" className="secondary-action" onClick={() => onNavigate("before-after")} style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                        <Scale size={16} /> Abrir Simulador Antes vs. Ahora y Decisión Estocástica (05B) <ArrowRight size={15} />
                      </button>
                    )}
                    <small style={{ color: "#4b5f79", fontSize: 12 }}>La referencia solo contratos equivale a minimizar costos con ingreso fijo.</small>
                  </div>
                  {referenceError && <p role="alert">{referenceError}</p>}
                  {reference && reference.input_snapshot.reference_for_run_id === run.id && (
                    <>
                      {reference.status === "failed" && <p role="alert">La referencia no pudo resolverse: {reference.error_message}</p>}
                      {["queued", "running"].includes(reference.status) && <p>Calculando referencia…</p>}
                      {reference.status === "succeeded" && (
                        <>
                          <div className="resource-table optimization-table" style={{ marginTop: 14 }}>
                            <table>
                              <thead><tr><th scope="col">Indicador</th><th scope="col">Solo contratos</th><th scope="col">Plan optimizado</th></tr></thead>
                              <tbody>
                                <tr><td>Margen modelado</td><td>{usd(reference.result_summary.modeled_margin)}</td><td>{usd(summary.modeled_margin)}</td></tr>
                                <tr><td>Producción</td><td>{number(reference.result_summary.total_production)}</td><td>{number(summary.total_production)}</td></tr>
                                <tr><td>Ventas contractuales</td><td>{number(reference.result_summary.contract_demand_fulfilled)}</td><td>{number(summary.contract_demand_fulfilled)}</td></tr>
                                <tr><td>Ventas opcionales</td><td>{number(reference.result_summary.non_contract_sales_accepted)}</td><td>{number(summary.non_contract_sales_accepted)}</td></tr>
                                <tr><td>Utilización máxima</td><td>{percent(reference.result_summary.max_machine_utilization_pct)}</td><td>{percent(summary.max_machine_utilization_pct)}</td></tr>
                              </tbody>
                            </table>
                          </div>
                          <p>
                            Diferencia de margen: <strong>{usd(numeric(summary.modeled_margin) - numeric(reference.result_summary.modeled_margin))}</strong>.{" "}
                            {numeric(reference.result_summary.modeled_margin) > 0
                              ? `Variación relativa: ${percent((numeric(summary.modeled_margin) - numeric(reference.result_summary.modeled_margin)) / numeric(reference.result_summary.modeled_margin) * 100)}.`
                              : "No se calcula variación relativa porque el margen de referencia no es positivo."}
                          </p>
                          <details className="optimization-technical">
                            <summary>Datos técnicos de la comparación</summary>
                            <p>Corrida optimizada: {run.id} · Referencia: {reference.id}. Residuo máximo: {number(reference.result_summary.max_constraint_violation, 6)} (tolerancia {number(reference.result_summary.validation_tolerance, 6)}).</p>
                          </details>
                        </>
                      )}
                    </>
                  )}
                </section>
              )}

              <section className="optimization-results-grid">
                <article className="optimization-panel optimization-chart-panel">
                  <div className="optimization-panel-heading"><div><p className="eyebrow">Plan agregado</p><h2>Producción, ventas e inventario por periodo</h2></div><span>Escenario {run.scenario}</span></div>
                  <p className="optimization-chart-help">Las barras muestran las ventas por periodo; las líneas muestran cuánto se produce y cuánto queda almacenado al final.</p>
                  <div className="optimization-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart data={periods} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                        <CartesianGrid stroke="#e9edf3" strokeDasharray="3 3" />
                        <XAxis dataKey="period" tick={{ fontSize: 12, fill: "#4b5f79" }} />
                        <YAxis tick={{ fontSize: 12, fill: "#4b5f79" }} tickFormatter={(value) => number(value, 0)} />
                        <Tooltip formatter={(value) => number(value as number, 0)} />
                        <Legend wrapperStyle={{ fontSize: "12px" }} />
                        <Bar dataKey="contract" name="Contrato" stackId="sales" fill="#0f62fe" />
                        <Bar dataKey="optional" name="Sin contrato" stackId="sales" fill="#0d9488" />
                        <Line type="monotone" dataKey="production" name="Producción" stroke="#d97706" strokeWidth={2.2} dot={{ r: 2 }} />
                        <Line type="monotone" dataKey="inventory" name="Inventario final" stroke="#4f46e5" strokeWidth={1.8} dot={{ r: 2 }} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                </article>
                <article className="optimization-panel cost-breakdown">
                  <div className="optimization-panel-heading"><div><p className="eyebrow">Ingresos menos costos</p><h2>Desglose económico</h2></div><span>USD</span></div>
                  <CostRow label="Ingreso contractual" value={summary.contract_revenue} positive />
                  <CostRow label="Ingreso no contractual" value={summary.non_contract_revenue} positive />
                  <CostRow label="Costo de producto" value={summary.product_cost} />
                  <CostRow label="Máquina regular" value={summary.regular_machine_cost} />
                  <CostRow label="Tiempo extraordinario" value={summary.overtime_machine_cost} />
                  <CostRow label="Inventario" value={summary.holding_cost} />
                  {numeric(summary.setup_cost) > 0 && <CostRow label="Setup / Cambios" value={summary.setup_cost} />}
                  {numeric(summary.maintenance_cost) > 0 && <CostRow label="Mantenimiento" value={summary.maintenance_cost} />}
                  <div className="cost-total"><span>Margen operativo modelado</span><strong>{usd(summary.modeled_margin)}</strong></div>
                  <CostRow label="Penalización de demanda opcional" value={summary.stockout_penalty_cost} />
                  <div className="cost-total"><span>Objetivo penalizado</span><strong>{usd(run.objective_value)}</strong></div>
                  {numeric(summary.stockout_opportunity_cost) > 0 && <p>Costo de oportunidad informativo {usd(summary.stockout_opportunity_cost)}</p>}
                </article>
              </section>

              <section className="optimization-panel">
                <div className="optimization-panel-heading"><div><p className="eyebrow">Decisiones del modelo</p><h2>Plan por producto y periodo</h2></div><span>{run.product_plans.length} registros</span></div>
                <div className="resource-table optimization-table">
                  <table>
                    <thead><tr><th scope="col">Periodo</th><th scope="col">Producto</th><th scope="col">Producción (m)</th><th scope="col">Contrato</th><th scope="col">Sin contrato</th><th scope="col">Inventario final</th><th scope="col">Ingreso total</th></tr></thead>
                    <tbody>{run.product_plans.map((item) => <tr key={`${item.product_code}-${item.period}`}><td>{item.period}</td><td><span className="table-code">{item.product_code}</span></td><td>{number(item.production, 0)}</td><td>{number(item.contract_demand, 0)}</td><td>{number(item.non_contract_sales, 0)}</td><td>{number(item.ending_inventory, 0)}</td><td>{usd(numeric(item.contract_revenue) + numeric(item.non_contract_revenue))}</td></tr>)}</tbody>
                  </table>
                </div>
              </section>

              <section className="optimization-panel">
                <div className="optimization-panel-heading"><div><p className="eyebrow">Uso de capacidad</p><h2>Mayores utilizaciones de máquina</h2></div><span>12 valores más altos</span></div>
                <div className="resource-table optimization-table">
                  <table>
                    <thead><tr><th scope="col">Máquina</th><th scope="col">Periodo</th><th scope="col">Uso regular (s)</th><th scope="col">Uso extra (s)</th><th scope="col">Utilización</th><th scope="col">Costo</th></tr></thead>
                    <tbody>{bottlenecks.map((item) => <tr key={`${item.machine_code}-${item.period}`}><td><span className="table-code">{item.machine_code}</span></td><td>{item.period}</td><td>{number(item.regular_used)}</td><td>{number(item.overtime_used)}</td><td><span className={`utilization-pill ${numeric(item.utilization_pct) >= 90 ? "critical" : ""}`}>{percent(item.utilization_pct)}</span></td><td>{usd(item.machine_cost)}</td></tr>)}</tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {run?.status === "succeeded" && <details className="optimization-technical optimization-panel"><summary>Ver cómo se calculó el resultado</summary><RunExplanation run={run} /></details>}

          <section className="optimization-panel run-history">
            <div className="optimization-panel-heading"><div><p className="eyebrow">Trazabilidad</p><h2>Planes y cálculos recientes</h2></div><span>{overview.recent_runs.length}</span></div>
            <div className="run-list">
              {overview.recent_runs.length ? overview.recent_runs.map((item) => (
                <button type="button" className={run?.id === item.id ? "selected" : ""} key={item.id} onClick={() => loadRun(item.id)}>
                  <span className={`run-dot ${item.status}`} />
                  <div>
                    <strong>
                      {item.result_summary.plan_type === "contract_only" ? "Referencia · " : item.result_summary.objective_mode === "minimize_cost" ? "Legado (mín. costo) · " : ""}
                      Escenario {item.scenario} · {item.contract_code} {percent(numeric(item.flexibility) * 100)}
                    </strong>
                    <small>{date(item.created_at)} · {item.solver_name}{item.solver_version ? ` ${item.solver_version}` : ""}</small>
                  </div>
                  <b>{statusLabel(item.status)}</b>
                </button>
              )) : <p>Todavía no hay planes guardados. Elige las condiciones de arriba y pulsa Ejecutar optimización.</p>}
            </div>
          </section>

        </>
      )}
    </div>
  );
}

function OptimizationMetric({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: string; detail: string }) {
  return <article><span className="resource-metric-icon optimization">{icon}</span><div><small>{label}</small><strong>{value}</strong><p>{detail}</p></div></article>;
}

function RunStatus({ run }: { run: OptimizationRunDetail }) {
  const working = ["queued", "running"].includes(run.status);
  if (run.status === "succeeded") {
    const schedule = run.input_snapshot.production_schedule;
    const feasibleOnly = run.solver_status === "schedule_feasible";
    const title = schedule
      ? feasibleOnly ? "Plan viable verificado en el 3D" : "Plan óptimo verificado en el 3D"
      : run.input_snapshot.plan_type === "contract_only" ? "Referencia de solo contratos guardada" : "Plan mensual guardado";
    return <section className="optimization-run-state success"><CheckCircle2 size={20} /><div><strong>{title}</strong><p>Objetivo {usd(run.objective_value)}{schedule ? ` · ${schedule.length} meses validados` : ` · HiGHS ${run.solver_version}`}{feasibleOnly && run.result_summary.schedule_gap_usd != null ? ` · distancia a la cota superior ${usd(run.result_summary.schedule_gap_usd)}` : ""}</p></div><span>{feasibleOnly ? "Máximo sin certificar" : schedule ? "Óptimo" : "Modelo mensual"}</span></section>;
  }
  if (run.status === "failed") return <section className="optimization-run-state failed"><AlertTriangle size={20} /><div><strong>La ejecución no pudo completarse</strong><p>{run.error_message ?? "El solver no produjo una solución."}</p></div><span>{run.error_code ?? "Error"}</span></section>;
  const phase = { solving: "Calculando el plan", validating_schedule: "Comprobando las secuencias en el 3D", resolving_schedule: "Recalculando las cantidades y los meses" }[run.phase] ?? "Preparando la optimización";
  return <section className="optimization-run-state working"><RefreshCw size={20} className={working ? "is-spinning" : ""} /><div><strong>{phase}</strong><p>El cálculo continúa en segundo plano. Puedes navegar y volver a este módulo.</p></div><span>{statusLabel(run.status)}</span></section>;
}

function CostRow({ label, value, positive = false }: { label: string; value: OptimizationNumeric | string | null | undefined; positive?: boolean }) {
  return <div className="cost-row"><span>{label}</span><strong className={positive ? "positive-value" : ""}>{positive ? "+" : "−"}{usd(value as OptimizationNumeric | null | undefined)}</strong></div>;
}

function statusLabel(status: string) {
  return ({ queued: "En cola", running: "En proceso", succeeded: "Completada", failed: "Fallida" } as Record<string, string>)[status] ?? status;
}
