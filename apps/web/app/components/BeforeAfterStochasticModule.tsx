"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Award,
  BarChart3,
  CheckCircle2,
  Database,
  RefreshCw,
  Scale,
  ShieldAlert,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ModuleRecovery } from "./ModuleRecovery";
import { authenticatedFetch } from "../lib/api";
import {
  CHANGEOVER_TIME_PRESENT,
  MAINTENANCE_PROFILES,
  REACTIVE_BUFFER_PCT,
  REACTIVE_CAPTURE_PCT,
  SETUP_COST_PER_LOT,
} from "../lib/operational-assumptions";
import type { ProductionOptimizationOverview } from "../lib/production-optimization-types";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

type BeforeAfterMetrics = {
  margin: number;
  total_revenue: number;
  total_cost: number;
  product_cost: number;
  regular_machine_cost: number;
  overtime_machine_cost: number;
  holding_cost: number;
  maintenance_breakdown_cost: number;
  setup_cost: number;
  emergency_outsourcing_cost: number;
  stockout_unmet_units: number;
  stockout_opportunity_cost: number;
  overstock_units: number;
  total_production: number;
  non_contract_sales: number;
  service_rate_pct: number;
  max_utilization_pct: number;
  active_lots: number;
};

type SolverCertificate = {
  status: string;
  optimal_within_tolerance: boolean;
  upper_bound: number | null;
  relative_gap: number | null;
  elapsed_seconds: number;
};

type BeforeAfterStep = {
  key: string;
  label: string;
  margin: number;
  total_revenue: number;
  total_cost: number;
  service_rate_pct: number;
  unmet_units: number;
  overstock_units: number;
  max_utilization_pct: number;
  active_lots: number;
  solver?: SolverCertificate | null;
};

type BeforeAfterBridgeItem = {
  label: string;
  value: number;
};

type PrincipalComparison = {
  source_of_truth: string;
  before_reference: BeforeAfterMetrics & {
    policy_name: string;
    des_evaluated: boolean;
    effective_objective_zef: number;
    optional_penalty_pn: number;
    maintenance_fixed_cost: number;
    maintenance_repair_cost: number;
    contracts_fulfilled: boolean;
    contract_shortage_units: number;
    contract_fulfillment_pct: number;
    comparable_at_full_contract_service: boolean;
    comparability_note: string;
    accounting_policy: string;
    total_planned_production: number;
    total_work_in_process: number;
    total_late_production: number;
  };
  after_principal: BeforeAfterMetrics & {
    run_id: string;
    dataset_id: string;
    optimization_mode: string;
    solver_status: string | null;
    engine_fingerprint?: string | null;
    effective_objective_zef: number;
    aggregate_margin_ma: number;
    aggregate_objective_za: number;
    optional_penalty_pn: number;
    maintenance_fixed_cost: number;
    maintenance_repair_cost: number;
    contracts_fulfilled: boolean;
    contract_shortage_units: number;
    contract_fulfillment_pct: number;
  };
  delta: {
    margin_delta_usd: number;
    effective_objective_delta_usd: number;
    margin_improvement_pct: number | null;
    revenue_delta_usd: number;
    cost_delta_usd: number;
    optional_opportunity_cost_delta_usd: number;
    service_rate_delta_pts: number;
    contract_shortage_delta_units: number;
    overstock_delta_units: number;
  };
  period_comparison: Array<{
    period: number;
    before_margin: number;
    after_margin: number;
    before_cost: number;
    after_cost: number;
    before_unmet_demand: number;
    after_unmet_demand: number;
    before_inventory: number;
    after_inventory: number;
  }>;
  cost_bridge: Array<{
    category: string;
    before: number;
    after: number;
    difference: number;
  }>;
  comparability: {
    same_dataset: boolean;
    same_scenario: boolean;
    same_operational_assumptions: boolean;
    same_evaluator: boolean;
    before_contracts_fulfilled: boolean;
    comparable_at_full_contract_service: boolean;
    note: string;
  };
};

type BeforeAfterResponse = {
  run_id: string;
  scenario: number;
  contract_code: string;
  flexibility: number;
  base_run_margin?: number;
  principal_comparison?: PrincipalComparison;
  auxiliary_laboratory_note?: string;
  present: BeforeAfterMetrics;
  optimized: BeforeAfterMetrics;
  steps: BeforeAfterStep[];
  bridge: BeforeAfterBridgeItem[];
  delta: {
    margin_gain_usd: number;
    margin_improvement_pct: number | null;
    cost_reduction_usd: number;
    revenue_gain_usd: number;
    stockout_reduction_usd: number;
    service_rate_gain_pts: number;
    roi_pct: number;
    academic_note?: string;
  };
  period_comparison: Array<{
    period: number;
    present_margin: number;
    optimized_margin: number;
    present_cost: number;
    optimized_cost: number;
    present_unmet_demand: number;
    optimized_unmet_demand: number;
    present_inventory: number;
    optimized_inventory: number;
  }>;
  cost_bridge: Array<{
    category: string;
    present: number;
    optimized: number;
    difference: number;
  }>;
};

type StochasticResponse = {
  analysis_id?: string;
  dataset: { id: string; original_filename: string; version: string };
  contract_code: string;
  flexibility: number;
  hurwicz_alpha: number;
  method: {
    contract_shortage_penalty_usd_per_m: number;
    monte_carlo_seed: number;
    rp_solver: SolverCertificate;
    value_comparison: { consistent: boolean; solves_optimal_within_tolerance: boolean; tolerance_usd: number };
  };
  summary: {
    wait_and_see_ws: number;
    stochastic_rp: number;
    expected_value_eev: number;
    evpi: number;
    vss: number;
    scenario_count: number;
    evpi_pct_of_rp: number;
    vss_pct_of_rp: number;
  };
  scenarios: Array<{
    scenario: number;
    source_probability: number;
    normalized_probability: number;
    wait_and_see_margin: number;
    stochastic_rp_margin: number;
    eev_margin: number;
    ws_production: number;
    ws_optional_sales: number;
    rp_shortage_units: number;
    eev_shortage_units: number;
  }>;
  decision_matrix: Array<{
    strategy: string;
    scenario_margins: Record<string, number>;
    expected_value: number;
    laplace: number;
    wald_maximin: number;
    maximax: number;
    hurwicz: number;
    savage_max_regret: number;
  }>;
  criteria_winners: Record<string, string>;
  first_stage_plan: Array<{ product_code: string; total_production: number; active_periods: number }>;
  monte_carlo: {
    iterations: number;
    demand_volatility_pct: number;
    breakdown_probability_pct: number;
    mean: number;
    std: number;
    min: number;
    max: number;
    p5: number;
    p25: number;
    p50: number;
    p75: number;
    p95: number;
    cvar_5: number;
    prob_positive_margin_pct: number;
    expected_stockout_units: number;
    expected_contract_shortage: number;
    expected_optional_unmet: number;
    histogram: Array<{ bin_min: number; bin_max: number; label: string; count: number }>;
  };
};

const usd = (val: number | null | undefined) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(Number(val ?? 0));
const signedUsd = (val: number | null | undefined) => {
  const n = Number(val ?? 0);
  return `${n >= 0 ? "+" : ""}${usd(n)}`;
};
const signedNum = (val: number | null | undefined, digits = 2) => {
  const n = Number(val ?? 0);
  return `${n >= 0 ? "+" : ""}${n.toLocaleString("es-PE", { maximumFractionDigits: digits })}`;
};
const num = (val: number | null | undefined, digits = 2) =>
  Number(val ?? 0).toLocaleString("es-PE", { maximumFractionDigits: digits });

export function BeforeAfterStochasticModule({ onNavigate }: { onNavigate?: (id: string) => void } = {}) {
  const [tab, setTab] = useState<"before-after" | "stochastic">("before-after");
  const [overview, setOverview] = useState<ProductionOptimizationOverview | null>(null);
  const [runId, setRunId] = useState("");
  const [baData, setBaData] = useState<BeforeAfterResponse | null>(null);
  const [baLoading, setBaLoading] = useState(false);
  const [baError, setBaError] = useState<string | null>(null);

  // Present (Antes) tunable parameters — synchronized with backend assumptions
  const [presentDowntimePct, setPresentDowntimePct] = useState(String(MAINTENANCE_PROFILES.corrective.downtime_pct));
  const [presentChangeoverTime, setPresentChangeoverTime] = useState(String(CHANGEOVER_TIME_PRESENT));
  const [presentSetupCost, setPresentSetupCost] = useState(String(SETUP_COST_PER_LOT));
  const [presentCorrectiveCost, setPresentCorrectiveCost] = useState(String(MAINTENANCE_PROFILES.corrective.cost_per_machine));
  const [presentCapturePct, setPresentCapturePct] = useState(String(REACTIVE_CAPTURE_PCT));
  const [presentOverstockPct, setPresentOverstockPct] = useState(String(REACTIVE_BUFFER_PCT));

  // Stochastic controls
  const [termKey, setTermKey] = useState("");
  const [hurwiczAlpha, setHurwiczAlpha] = useState(0.5);
  const [demandVolatility, setDemandVolatility] = useState("15");
  const [breakdownProb, setBreakdownProb] = useState("10");
  const [stochData, setStochData] = useState<StochasticResponse | null>(null);
  const [stochLoading, setStochLoading] = useState(false);
  const [stochError, setStochError] = useState<string | null>(null);

  const [initError, setInitError] = useState<string | null>(null);

  const loadBeforeAfter = useCallback(async (targetRunId: string) => {
    if (!targetRunId) return;
    setBaLoading(true);
    setBaError(null);
    try {
      const qs = new URLSearchParams({
        present_downtime_pct: String(Number(presentDowntimePct) || 0),
        present_changeover_time: String(Number(presentChangeoverTime) || 0),
        present_setup_cost: String(Number(presentSetupCost) || 0),
        present_corrective_cost_per_machine: String(Number(presentCorrectiveCost) || 0),
        present_commercial_capture_pct: String(Math.max(10, Math.min(100, Number(presentCapturePct) || 72))),
        present_overstock_buffer_pct: String(Number(presentOverstockPct) || 0),
      });
      const res = await authenticatedFetch(`${api}/production-optimization/runs/${targetRunId}/before-after?${qs.toString()}`, { cache: "no-store" });
      const payload = await res.json();
      if (!res.ok) throw new Error(payload.detail ?? "No se pudo calcular el comparativo Antes vs. Ahora.");
      setBaData(payload as BeforeAfterResponse);
    } catch (err) {
      setBaError(err instanceof Error ? err.message : "Error al calcular Antes vs. Ahora.");
    } finally {
      setBaLoading(false);
    }
  }, [presentDowntimePct, presentChangeoverTime, presentSetupCost, presentCorrectiveCost, presentCapturePct, presentOverstockPct]);

  const loadStochastic = useCallback(async (selectedTerm: string) => {
    setStochLoading(true);
    setStochError(null);
    try {
      const qs = new URLSearchParams({
        hurwicz_alpha: String(hurwiczAlpha),
        demand_volatility_pct: String(Math.max(0, Math.min(60, demandVolatility.trim() ? Number(demandVolatility) : 15))),
        breakdown_probability_pct: String(Math.max(0, Math.min(60, breakdownProb.trim() ? Number(breakdownProb) : 10))),
        monte_carlo_iterations: "300",
      });
      if (selectedTerm && selectedTerm.includes(":")) {
        const [contractCode, flex] = selectedTerm.split(":");
        qs.set("contract_code", contractCode);
        qs.set("flexibility", flex);
      }
      const res = await authenticatedFetch(`${api}/production-optimization/stochastic-analysis?${qs.toString()}`, { method: "POST", cache: "no-store" });
      const payload = await res.json();
      if (!res.ok) throw new Error(payload.detail ?? "No se pudo calcular el análisis estocástico.");
      setStochData(payload as StochasticResponse);
    } catch (err) {
      setStochError(err instanceof Error ? err.message : "Error al calcular análisis estocástico.");
    } finally {
      setStochLoading(false);
    }
  }, [hurwiczAlpha, demandVolatility, breakdownProb]);

  async function downloadStochasticEvidence(analysisId: string) {
    try {
      const response = await authenticatedFetch(`${api}/production-optimization/stochastic-analysis/runs/${analysisId}`);
      if (!response.ok) throw new Error("No se pudo consultar el análisis guardado.");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `optifactory-estocastico-${analysisId}.json`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setStochError(error instanceof Error ? error.message : "No se pudo exportar el análisis.");
    }
  }

  const loadOverview = useCallback(async () => {
    setInitError(null);
    try {
      const res = await authenticatedFetch(`${api}/production-optimization/overview`, { cache: "no-store" });
      const payload = await res.json();
      if (!res.ok) throw new Error(payload.detail ?? "No se pudieron consultar las ejecuciones.");
      const ov = payload as ProductionOptimizationOverview;
      setOverview(ov);
      const validRuns = ov.recent_runs.filter((r) => r.status === "succeeded" && r.result_summary.plan_type !== "contract_only");
      const firstId = validRuns[0]?.id ?? ov.recent_runs.find((r) => r.status === "succeeded")?.id ?? "";
      setRunId((curr) => (curr && validRuns.some((r) => r.id === curr) ? curr : firstId));
      const firstTerm = ov.contract_terms[0] ? `${ov.contract_terms[0].contract_code}:${String(ov.contract_terms[0].flexibility)}` : "";
      setTermKey((curr) => curr || firstTerm);
    } catch (err) {
      setInitError(err instanceof Error ? err.message : "No se pudo inicializar el módulo 05B.");
    }
  }, []);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (tab === "before-after" && runId && !baData && !baLoading) {
      void loadBeforeAfter(runId);
    }
  }, [tab, runId, baData, baLoading, loadBeforeAfter]);

  const [stochCheckedSaved, setStochCheckedSaved] = useState(false);

  const loadLatestStochastic = useCallback(async (selectedTerm: string) => {
    try {
      const qs = new URLSearchParams();
      if (selectedTerm && selectedTerm.includes(":")) {
        const [contractCode, flex] = selectedTerm.split(":");
        qs.set("contract_code", contractCode);
        qs.set("flexibility", flex);
      }
      const res = await authenticatedFetch(`${api}/production-optimization/stochastic-analysis/latest?${qs.toString()}`, { cache: "no-store" });
      if (res.ok) {
        const payload = await res.json();
        if (payload?.saved) {
          setStochData(payload.saved as StochasticResponse);
        }
      }
    } catch {
      // Non-blocking lookup; user can always click to execute.
    } finally {
      setStochCheckedSaved(true);
    }
  }, []);

  useEffect(() => {
    if (tab === "stochastic" && termKey && !stochData && !stochLoading && !stochCheckedSaved) {
      void loadLatestStochastic(termKey);
    }
  }, [tab, termKey, stochData, stochLoading, stochCheckedSaved, loadLatestStochastic]);

  const succeededRuns = useMemo(
    () => overview?.recent_runs.filter((r) => r.status === "succeeded" && r.result_summary.plan_type !== "contract_only") ?? [],
    [overview]
  );

  const bridgeChartData = useMemo(() => {
    if (!baData?.steps?.length || !baData.bridge?.length) return [];
    const first = baData.steps[0];
    const last = baData.steps[baData.steps.length - 1];
    return [
      { label: "Antes (A)", value: first.margin, fill: "#e11d48" },
      ...baData.bridge.map((item) => ({
        label: item.label,
        value: item.value,
        fill: item.value >= 0 ? "#0f62fe" : "#d97706",
      })),
      { label: "Ahora (D)", value: last.margin, fill: "#0d9488" },
    ];
  }, [baData]);

  return (
    <div className="module-view">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">Módulo 05B · Evaluación Comparativa e Incertidumbre</p>
          <div className="module-title-row">
            <span><Scale size={23} /></span>
            <h1>Comparativo Antes vs. Después y Decisión Estocástica</h1>
          </div>
          <p>
            Contrasta la corrida principal persistida del Módulo 05 frente a una referencia académica convencional independiente
            (sin MILP ni anticipación multiperíodo) bajo el mismo dataset, escenario y evaluador, y evalúa planes bajo incertidumbre
            con programación estocástica de dos etapas y Monte Carlo.
          </p>
        </div>
        <span className="module-status available"><span className="connection-dot" />HiGHS MILP + Estocástico</span>
      </section>

      {overview && (
        <section className="active-source-strip">
          <Database size={17} />
          <div><small>Dataset activo</small><strong>{overview.dataset.original_filename}</strong></div>
          <span>{overview.dataset.version}</span>
          <span>{succeededRuns.length} planes listos para comparar</span>
          <button type="button" onClick={loadOverview} aria-label="Actualizar módulo"><RefreshCw size={16} /></button>
        </section>
      )}

      {initError && <section className="resource-state error"><AlertTriangle size={22} /><div><strong>Error al cargar</strong><p>{initError}</p></div></section>}
      {initError && <ModuleRecovery needsPlan={true} />}

      <section className="resource-tabs" role="tablist" aria-label="Vistas del módulo 05B">
        <button type="button" role="tab" aria-selected={tab === "before-after"} className={tab === "before-after" ? "active" : ""} onClick={() => setTab("before-after")}>
          <TrendingUp size={17} /> Antes vs. Ahora
        </button>
        <button type="button" role="tab" aria-selected={tab === "stochastic"} className={tab === "stochastic" ? "active" : ""} onClick={() => setTab("stochastic")}>
          <Activity size={17} /> Decisión estocástica
        </button>
      </section>

      {tab === "before-after" && (
        <>
          {!succeededRuns.length && overview && (
            <section className="optimization-panel">
              <h2>Primero ejecuta un plan en el Módulo 05</h2>
              <p>Para ejecutar el comparativo, selecciona una corrida completada del módulo 05.</p>
              {onNavigate && (
                <button type="button" className="optimization-run-button" style={{ marginTop: 12 }} onClick={() => onNavigate("optimization")}>
                  Ir a Optimización (M05) <ArrowRight size={16} />
                </button>
              )}
            </section>
          )}

          {succeededRuns.length > 0 && (
            <>
              <section className="planning-run-selector" style={{ flexWrap: "wrap", gap: 16 }}>
                <div>
                  <p className="eyebrow">Paso 1 · Plan optimizado base</p>
                  <strong>Comparar situación actual (Antes) vs. Plan OptiFactory (Ahora)</strong>
                  <small>Mismo dataset, escenario y pedidos contractuales obligatorios.</small>
                </div>
                <label>
                  Plan optimizado a comparar
                  <select
                    value={runId}
                    onChange={(e) => {
                      setRunId(e.target.value);
                      void loadBeforeAfter(e.target.value);
                    }}
                  >
                    {succeededRuns.map((r) => (
                      <option key={r.id} value={r.id}>
                        Escenario {r.scenario} · {r.contract_code} {(Number(r.flexibility) * 100).toFixed(0)}% · {usd(Number(r.result_summary.modeled_margin ?? 0))}
                      </option>
                    ))}
                  </select>
                </label>
              </section>

              <section className="optimization-panel">
                <div className="optimization-panel-heading">
                  <div>
                    <p className="eyebrow">Parámetros del presente operativo (Antes)</p>
                    <h2>Condiciones de la planta antes de optimizar</h2>
                  </div>
                  <span>Totalmente configurable</span>
                </div>
                <p>Ajusta las ineficiencias actuales de operación reactiva (paradas sin mantenimiento, cambios lentos, sobreinventario y captura comercial parcial) y recalcula el comparativo.</p>
                <div className="scenario-inputs">
                  <label>Paradas sin mantenimiento (%)<input type="number" min="0" max="60" step="0.5" value={presentDowntimePct} onChange={(e) => setPresentDowntimePct(e.target.value)} /></label>
                  <label>Tiempo de cambio por lote (s)<input type="number" min="0" step="600" value={presentChangeoverTime} onChange={(e) => setPresentChangeoverTime(e.target.value)} /></label>
                  <label>Costo setup / lote (USD)<input type="number" min="0" step="10" value={presentSetupCost} onChange={(e) => setPresentSetupCost(e.target.value)} /></label>
                  <label>Costo correctivo / máquina (USD)<input type="number" min="0" step="50" value={presentCorrectiveCost} onChange={(e) => setPresentCorrectiveCost(e.target.value)} /></label>
                  <label>Captura comercial reactiva (%)<input type="number" min="10" max="100" step="5" value={presentCapturePct} onChange={(e) => setPresentCapturePct(e.target.value)} /></label>
                  <label>Colchón overstock reactivo (%)<input type="number" min="0" max="100" step="2" value={presentOverstockPct} onChange={(e) => setPresentOverstockPct(e.target.value)} /></label>
                </div>
                <button type="button" className="optimization-run-button" disabled={baLoading || !runId} onClick={() => loadBeforeAfter(runId)}>
                  {baLoading ? <RefreshCw size={16} className="is-spinning" /> : <Scale size={16} />}
                  {baLoading ? "Simulando comparativo…" : "Recalcular Comparativo Antes vs. Ahora"}
                </button>
              </section>

              {baError && <section className="resource-state error"><AlertTriangle size={20} /><div><strong>Error en comparativo</strong><p>{baError}</p></div></section>}

              {baData && baData.principal_comparison && (() => {
                const pc = baData.principal_comparison;
                const before = pc.before_reference;
                const after = pc.after_principal;
                return (
                  <>
                    <section className="pitch-banner">
                      <h2>Comparación Principal · Referencia Académica (Antes) vs. Corrida Persistida M05 (Después)</h2>
                      <p style={{ fontSize: 13 }}>
                        Fuente de verdad del estado &quot;Después&quot;: corrida persistida <code>{after.run_id.slice(0, 8)}</code> · modo{" "}
                        <strong>{after.optimization_mode === "integrated" ? "Integrado (MILP + DES)" : "Legacy (MILP agregado)"}</strong> · estado{" "}
                        <code>{after.solver_status ?? "—"}</code>
                        {after.engine_fingerprint && <> · huella <code>{after.engine_fingerprint.slice(0, 17)}…</code></>}
                      </p>
                      <div className="pitch-cards">
                        <article className="pitch-card is-present">
                          <small>Antes · Referencia académica independiente (L4L/FIFO)</small>
                          <strong>{usd(before.margin)}</strong>
                          <span>
                            Z_ef {usd(before.effective_objective_zef)} · Costo total {usd(before.total_cost)}
                            <br />Contratos {num(before.contract_fulfillment_pct)}% · Servicio opcional {num(before.service_rate_pct)}%
                          </span>
                        </article>
                        <article className="pitch-card is-optimized">
                          <small>Después · Corrida principal persistida (M05)</small>
                          <strong>{usd(after.margin)}</strong>
                          <span>
                            Z_ef {usd(after.effective_objective_zef)} · Z_A {usd(after.aggregate_objective_za)} · Costo {usd(after.total_cost)}
                            <br />Contratos 100 % · Servicio opcional {num(after.service_rate_pct)}% · {after.active_lots} lotes
                          </span>
                        </article>
                        <article className="pitch-card is-delta">
                          <small>Diferencia de margen modelado (Después − Antes)</small>
                          <strong>{signedUsd(pc.delta.margin_delta_usd)}</strong>
                          <span>
                            {pc.delta.margin_improvement_pct !== null ? `${signedNum(pc.delta.margin_improvement_pct)}% variación relativa · ` : ""}
                            ΔZ_ef {signedUsd(pc.delta.effective_objective_delta_usd)} · {signedNum(pc.delta.service_rate_delta_pts)} pts servicio opcional
                          </span>
                        </article>
                      </div>
                      <p style={{ marginTop: 10, fontSize: 12.5, opacity: 0.92 }}>
                        <strong>Comparabilidad:</strong> {pc.comparability.note}
                      </p>
                    </section>

                    <section className="optimization-results-grid" style={{ marginTop: 14 }}>
                      <article className="optimization-panel">
                        <div className="optimization-panel-heading"><div><p className="eyebrow">Evolución mensual (P1–P12)</p><h2>Margen mensual: Referencia vs. Corrida Principal</h2></div><span>USD</span></div>
                        <div className="optimization-chart">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={pc.period_comparison} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                              <CartesianGrid stroke="#e6ebf2" strokeDasharray="3 3" />
                              <XAxis dataKey="period" tickFormatter={(v) => `P${v}`} tick={{ fontSize: 12 }} />
                              <YAxis tick={{ fontSize: 12 }} />
                              <Tooltip formatter={(val) => usd(val as number)} labelFormatter={(l) => `Periodo ${l}`} />
                              <Legend wrapperStyle={{ fontSize: "12px" }} />
                              <Bar dataKey="before_margin" name="Antes (Referencia L4L/FIFO)" fill="#e11d48" radius={[4, 4, 0, 0]} />
                              <Bar dataKey="after_margin" name="Después (Corrida principal M05)" fill="#0f62fe" radius={[4, 4, 0, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </article>

                      <article className="optimization-panel">
                        <div className="optimization-panel-heading"><div><p className="eyebrow">Estructura de costos</p><h2>Puente de costos (mismo evaluador)</h2></div><span>USD</span></div>
                        <div className="optimization-chart">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={pc.cost_bridge} margin={{ top: 10, right: 14, left: 0, bottom: 30 }}>
                              <CartesianGrid stroke="#e6ebf2" strokeDasharray="3 3" />
                              <XAxis dataKey="category" tick={{ fontSize: 10 }} interval={0} angle={-20} textAnchor="end" height={60} />
                              <YAxis tick={{ fontSize: 12 }} />
                              <Tooltip formatter={(val) => usd(val as number)} />
                              <Legend wrapperStyle={{ fontSize: "12px" }} />
                              <Bar dataKey="before" name="Antes (Referencia)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                              <Bar dataKey="after" name="Después (Principal)" fill="#0d9488" radius={[4, 4, 0, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </article>
                    </section>

                    <section className="optimization-panel" style={{ marginTop: 14 }}>
                      <div className="optimization-panel-heading"><div><p className="eyebrow">Auditoría comparativa principal</p><h2>Indicadores: Referencia Independiente vs. Corrida Persistida</h2></div><span>Escenario {baData.scenario}</span></div>
                      <p>{before.accounting_policy}</p>
                      <div className="resource-table optimization-table" role="region" aria-label="Comparación económica y producción al cierre" tabIndex={0} style={{ marginTop: 12 }}>
                        <table>
                          <thead>
                            <tr>
                              <th scope="col">Indicador operativo / económico</th>
                              <th scope="col">Antes (Referencia L4L/FIFO)</th>
                              <th scope="col">Después (Corrida principal M05)</th>
                              <th scope="col">Diferencia (Después − Antes)</th>
                            </tr>
                          </thead>
                          <tbody>
                            {[
                              ["Margen efectivo modelado (M_seq)", usd(before.margin), usd(after.margin), signedUsd(pc.delta.margin_delta_usd)],
                              ["Resultado efectivo penalizado (Z_ef = M_seq − P_N)", usd(before.effective_objective_zef), usd(after.effective_objective_zef), signedUsd(pc.delta.effective_objective_delta_usd)],
                              ["Ingresos totales reconocidos", usd(before.total_revenue), usd(after.total_revenue), signedUsd(pc.delta.revenue_delta_usd)],
                              ["Producción prevista (m)", num(before.total_planned_production), num(after.total_production), "—"],
                              ["Producción terminada al cierre (m)", num(before.total_production), num(after.total_production), signedNum(after.total_production - before.total_production)],
                              ["WIP al cierre · suma de diagnósticos mensuales (m)", num(before.total_work_in_process), after.optimization_mode === "integrated" ? "0" : "No verificado", "—"],
                              ["Producción tardía · extensión diagnóstica (m)", num(before.total_late_production), after.optimization_mode === "integrated" ? "0" : "No verificado", "—"],
                              ["Costo operativo total", usd(before.total_cost), usd(after.total_cost), signedUsd(pc.delta.cost_delta_usd)],
                              ["Costo de mantenimiento (programa + reparaciones)", usd(before.maintenance_breakdown_cost), usd(after.maintenance_breakdown_cost), signedUsd(after.maintenance_breakdown_cost - before.maintenance_breakdown_cost)],
                              ["Costo de setup / cambios de formato", usd(before.setup_cost), usd(after.setup_cost), signedUsd(after.setup_cost - before.setup_cost)],
                              ["Cumplimiento contractual (%)", `${num(before.contract_fulfillment_pct)}%`, `${num(after.contract_fulfillment_pct)}%`, `${signedNum(after.contract_fulfillment_pct - before.contract_fulfillment_pct)} pts`],
                              ["Faltante contractual (m)", num(before.contract_shortage_units, 0), num(after.contract_shortage_units, 0), signedNum(pc.delta.contract_shortage_delta_units, 0)],
                              ["Demanda opcional no atendida (m)", num(before.stockout_unmet_units, 0), num(after.stockout_unmet_units, 0), signedNum(after.stockout_unmet_units - before.stockout_unmet_units, 0)],
                              ["Variación en costo de oportunidad (demanda opcional no atendida)", usd(before.stockout_opportunity_cost), usd(after.stockout_opportunity_cost), signedUsd(pc.delta.optional_opportunity_cost_delta_usd)],
                              ["Unidades en Overstock (> 1.5x)", num(before.overstock_units, 0), num(after.overstock_units, 0), signedNum(pc.delta.overstock_delta_units, 0)],
                              ["Tasa de servicio opcional (%)", `${num(before.service_rate_pct)}%`, `${num(after.service_rate_pct)}%`, `${signedNum(pc.delta.service_rate_delta_pts)} pts`],
                            ].map(([label, bVal, aVal, dVal]) => (
                              <tr key={label}><td><strong>{label}</strong></td><td>{bVal}</td><td>{aVal}</td><td>{dVal}</td></tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  </>
                );
              })()}

              {baData && (
                <details className="optimization-panel" style={{ marginTop: 14 }}>
                  <summary style={{ cursor: "pointer", fontWeight: 700, fontSize: 15 }}>
                    Laboratorio auxiliar de políticas operativas (A → B → C → D · modelos agregados separados de la corrida principal)
                  </summary>
                  <p style={{ marginTop: 10, fontSize: 13 }}>
                    {baData.auxiliary_laboratory_note ?? baData.delta.academic_note}
                  </p>
                  <div className="pitch-cards" style={{ marginTop: 12 }}>
                    <article className="pitch-card is-present">
                      <small>Etapa A · Heurística reactiva (con emergencias externas)</small>
                      <strong>{usd(baData.present.margin)}</strong>
                      <span>
                        Costo {usd(baData.present.total_cost)} · Emergencias {usd(baData.present.emergency_outsourcing_cost)} · Servicio {num(baData.present.service_rate_pct)}%
                      </span>
                    </article>
                    <article className="pitch-card is-optimized">
                      <small>Etapa D · MILP agregado auxiliar (+ Predictivo + SMED)</small>
                      <strong>{usd(baData.optimized.margin)}</strong>
                      <span>
                        Costo {usd(baData.optimized.total_cost)} · Servicio {num(baData.optimized.service_rate_pct)}% · {baData.optimized.active_lots} lotes
                      </span>
                    </article>
                    <article className="pitch-card is-delta">
                      <small>Diferencia laboratorio auxiliar (D − A)</small>
                      <strong>{signedUsd(baData.delta.margin_gain_usd)}</strong>
                      <span>
                        {baData.delta.margin_improvement_pct !== null ? `${signedNum(baData.delta.margin_improvement_pct)}% variación relativa · ` : ""}
                        {signedNum(baData.delta.service_rate_gain_pts)} pts servicio opcional
                      </span>
                    </article>
                  </div>

                  {bridgeChartData.length > 0 && (
                    <section className="optimization-results-grid" style={{ marginTop: 14 }}>
                      <article className="optimization-panel">
                        <div className="optimization-panel-heading"><div><p className="eyebrow">Laboratorio auxiliar (A → B → C → D)</p><h2>Variación de margen por política</h2></div><span>USD</span></div>
                        <div className="optimization-chart">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={bridgeChartData} margin={{ top: 10, right: 14, left: 0, bottom: 20 }}>
                              <CartesianGrid stroke="#e6ebf2" strokeDasharray="3 3" />
                              <XAxis dataKey="label" tick={{ fontSize: 10 }} interval={0} angle={-12} textAnchor="end" height={52} />
                              <YAxis tick={{ fontSize: 12 }} />
                              <Tooltip formatter={(val) => usd(val as number)} />
                              <Bar dataKey="value" name="Variación de margen" radius={[6, 6, 0, 0]}>
                                {bridgeChartData.map((entry) => (
                                  <Cell key={entry.label} fill={entry.fill} />
                                ))}
                              </Bar>
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </article>

                      <article className="optimization-panel">
                        <div className="optimization-panel-heading"><div><p className="eyebrow">Trazabilidad auxiliar</p><h2>Tabla de evolución (4 etapas)</h2></div><span>Escenario {baData.scenario}</span></div>
                        <div className="resource-table optimization-table" style={{ marginTop: 10 }}>
                          <table>
                            <thead>
                              <tr>
                                <th scope="col">Etapa</th>
                                <th scope="col">Margen</th>
                                <th scope="col">Servicio</th>
                                <th scope="col">Uso pico</th>
                                <th scope="col">Lotes</th>
                                <th scope="col">Resultado del solver</th>
                              </tr>
                            </thead>
                            <tbody>
                              {baData.steps.map((st) => (
                                <tr key={st.key}>
                                  <th scope="row">{st.key} · {st.label}</th>
                                  <td><strong>{usd(st.margin)}</strong></td>
                                  <td>{num(st.service_rate_pct)}%</td>
                                  <td>{num(st.max_utilization_pct)}%</td>
                                  <td>{st.active_lots}</td>
                                  <td>{st.solver ? <>{st.solver.optimal_within_tolerance ? "Óptimo dentro de tolerancia" : "Factible"}{st.solver.relative_gap != null && <><br /><small>Brecha {num(st.solver.relative_gap * 100, 3)} %</small></>}</> : "Política heurística"}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </article>
                    </section>
                  )}
                </details>
              )}
            </>
          )}
        </>
      )}

      {tab === "stochastic" && (
        <>
          <section className="optimization-panel">
            <div className="optimization-panel-heading">
              <div><p className="eyebrow">Configuración estocástica y riesgo</p><h2>Programación en 2 Etapas, Criterios IO y Monte Carlo</h2></div>
              <span>Todos los escenarios simultáneos</span>
            </div>
            <div className="scenario-inputs">
              <label>
                Contrato y flexibilidad
                <select value={termKey} onChange={(e) => setTermKey(e.target.value)}>
                  {(overview?.contract_terms ?? []).map((t) => {
                    const k = `${t.contract_code}:${String(t.flexibility)}`;
                    return <option key={k} value={k}>{t.contract_code} · flex. {(Number(t.flexibility) * 100).toFixed(0)}% · desc. {(Number(t.discount) * 100).toFixed(0)}%</option>;
                  })}
                </select>
              </label>
              <label>
                Coeficiente Hurwicz α ({hurwiczAlpha.toFixed(2)})
                <input type="range" min="0" max="1" step="0.05" value={hurwiczAlpha} onChange={(e) => setHurwiczAlpha(Number(e.target.value))} />
              </label>
              <label>Volatilidad demanda Monte Carlo (%)<input type="number" min="0" max="60" step="1" value={demandVolatility} onChange={(e) => setDemandVolatility(e.target.value)} /></label>
              <label>Probabilidad de pérdida de capacidad por mes (%)<input type="number" min="0" max="60" step="1" value={breakdownProb} onChange={(e) => setBreakdownProb(e.target.value)} /></label>
            </div>
            <button type="button" className="optimization-run-button" disabled={stochLoading} onClick={() => loadStochastic(termKey)}>
              {stochLoading ? <RefreshCw size={16} className="is-spinning" /> : <Sparkles size={16} />}
              {stochLoading ? "Resolviendo 6 escenarios y Monte Carlo…" : "Ejecutar Decisión Estocástica y Monte Carlo"}
            </button>
          </section>

          {stochError && <section className="resource-state error"><AlertTriangle size={20} /><div><strong>Error en análisis estocástico</strong><p>{stochError}</p></div></section>}
          {stochLoading && !stochData && <section className="resource-state"><RefreshCw size={22} className="is-spinning" /><div><strong>Resolviendo optimización estocástica de 2 etapas</strong><p>Calculando Wait-and-See (WS), Aquí y Ahora (RP), Demanda Media (EEV), EVPI, VSS y 300 simulaciones Monte Carlo.</p></div></section>}

          {stochData && (
            <>
              <section className="resource-metric-grid">
                <article><span className="resource-metric-icon"><Award size={19} /></span><div><small>Plan estocástico (RP)</small><strong>{usd(stochData.summary.stochastic_rp)}</strong><p>{stochData.method.rp_solver.optimal_within_tolerance ? "Óptimo del modelo dentro de la tolerancia" : "Plan factible con máximo sin certificar"}</p></div></article>
                <article><span className="resource-metric-icon"><Sparkles size={19} /></span><div><small>Información Perfecta (WS)</small><strong>{usd(stochData.summary.wait_and_see_ws)}</strong><p>EVPI = {usd(stochData.summary.evpi)} ({num(stochData.summary.evpi_pct_of_rp)}%)</p></div></article>
                <article><span className="resource-metric-icon"><TrendingUp size={19} /></span><div><small>Valor de la solución estocástica (VSS)</small><strong>{usd(stochData.summary.vss)}</strong><p>Diferencia RP − EEV ({usd(stochData.summary.expected_value_eev)})</p></div></article>
                <article><span className="resource-metric-icon"><ShieldAlert size={19} /></span><div><small>Percentil 5 del margen (Monte Carlo)</small><strong>{usd(stochData.monte_carlo.p5)}</strong><p>Media {usd(stochData.monte_carlo.mean)} · Probabilidad de margen positivo {num(stochData.monte_carlo.prob_positive_margin_pct)} %</p></div></article>
              </section>
              <section className="optimization-panel">
                <h2>Alcance metodológico, validación y faltantes</h2>
                <p>
                  <strong>Modelo estocástico de 2 etapas (no multietapa mensual):</strong> las decisiones de 1.ª etapa{" "}
                  (<code>x, y, r, o</code>) son comunes para los {stochData.summary.scenario_count} escenarios (no anticipatividad);
                  la 2.ª etapa ajusta inventario, ventas opcionales y faltante contractual (<code>I, q, u</code>) por escenario{" "}
                  <code>s</code>. La penalización contractual <code>ψ</code> = {usd(stochData.method.contract_shortage_penalty_usd_per_m)}/m
                  es un supuesto académico configurable (Módulo 05 exige 100 % cumplimiento contractual sin faltante).
                </p>
                <p>
                  <strong>Prueba de estrés Monte Carlo:</strong> perturba demanda y disponibilidad con despacho heurístico rápido
                  (no resuelve LP exacto ni valida fallas físicas reales): promedio de{" "}
                  {num(stochData.monte_carlo.expected_contract_shortage)} m contractuales incumplidos y{" "}
                  {num(stochData.monte_carlo.expected_optional_unmet)} m opcionales sin atender.
                </p>
                {stochData.scenarios.some(row => row.rp_shortage_units > 0) && <p role="status">El plan RP tiene incumplimientos en al menos un escenario.</p>}
                {!stochData.method.value_comparison.consistent && <p role="status">WS ≥ RP ≥ EEV presenta una diferencia fuera de la tolerancia de {usd(stochData.method.value_comparison.tolerance_usd)}.</p>}
                {!stochData.method.value_comparison.solves_optimal_within_tolerance && <p>EVPI y VSS se calcularon con al menos una solución sin máximo certificado.</p>}
                {stochData.analysis_id && <button className="secondary-action" type="button" onClick={() => downloadStochasticEvidence(stochData.analysis_id!)}>Descargar resultados y datos de este análisis</button>}
              </section>

              <section className="optimization-results-grid" style={{ marginTop: 14 }}>
                <article className="optimization-panel">
                  <div className="optimization-panel-heading"><div><p className="eyebrow">Desempeño por escenario (1–6)</p><h2>Wait-and-See vs. Plan Estocástico RP vs. EEV</h2></div><span>USD</span></div>
                  <div className="optimization-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart data={stochData.scenarios} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                        <CartesianGrid stroke="#e6ebf2" strokeDasharray="3 3" />
                        <XAxis dataKey="scenario" tickFormatter={(v) => `Esc. ${v}`} tick={{ fontSize: 12 }} />
                        <YAxis tick={{ fontSize: 12 }} />
                        <Tooltip formatter={(val) => usd(val as number)} />
                        <Legend wrapperStyle={{ fontSize: "12px" }} />
                        <Bar dataKey="wait_and_see_margin" name="Wait-and-See (escenario conocido)" fill="#0f62fe" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="stochastic_rp_margin" name="Plan Estocástico (RP)" fill="#0d9488" radius={[4, 4, 0, 0]} />
                        <Line type="monotone" dataKey="eev_margin" name="Demanda Promedio (EEV)" stroke="#d97706" strokeWidth={2.5} dot={{ r: 4 }} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                </article>

                <article className="optimization-panel">
                  <div className="optimization-panel-heading"><div><p className="eyebrow">Simulación Monte Carlo ({stochData.monte_carlo.iterations} corridas)</p><h2>Distribución de margen bajo incertidumbre</h2></div><span>CVaR 5%: {usd(stochData.monte_carlo.cvar_5)}</span></div>
                  <div className="optimization-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={stochData.monte_carlo.histogram} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                        <CartesianGrid stroke="#e6ebf2" strokeDasharray="3 3" />
                        <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                        <YAxis tick={{ fontSize: 12 }} />
                        <Tooltip />
                        <Bar dataKey="count" name="Frecuencia" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 10, fontSize: 12, color: "#4b5f79" }}>
                    <span><strong>P5:</strong> {usd(stochData.monte_carlo.p5)}</span>
                    <span><strong>P25:</strong> {usd(stochData.monte_carlo.p25)}</span>
                    <span><strong>Mediana P50:</strong> {usd(stochData.monte_carlo.p50)}</span>
                    <span><strong>P75:</strong> {usd(stochData.monte_carlo.p75)}</span>
                    <span><strong>P95:</strong> {usd(stochData.monte_carlo.p95)}</span>
                  </div>
                </article>
              </section>

              <section className="optimization-panel">
                <div className="optimization-panel-heading"><div><p className="eyebrow">Teoría de decisiones bajo incertidumbre</p><h2>Matriz de decisión (6 criterios clásicos)</h2></div><span>α = {stochData.hurwicz_alpha.toFixed(2)}</span></div>
                <p>Compara cinco políticas de producción a partir de sus resultados evaluados en los escenarios del dataset.</p>
                <div className="resource-table optimization-table" style={{ marginTop: 12 }}>
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">Estrategia</th>
                        <th scope="col">Bayes (Esperado)</th>
                        <th scope="col">Laplace</th>
                        <th scope="col">Wald (Maximin)</th>
                        <th scope="col">Maximax</th>
                        <th scope="col">Hurwicz (α)</th>
                        <th scope="col">Savage (Max Regret ↓)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {stochData.decision_matrix.map((row) => (
                        <tr key={row.strategy}>
                          <td><strong>{row.strategy}</strong></td>
                          <td>{usd(row.expected_value)} {stochData.criteria_winners.bayes === row.strategy && <CheckCircle2 size={13} style={{ display: "inline", color: "#0d9488" }} />}</td>
                          <td>{usd(row.laplace)} {stochData.criteria_winners.laplace === row.strategy && <CheckCircle2 size={13} style={{ display: "inline", color: "#0d9488" }} />}</td>
                          <td>{usd(row.wald_maximin)} {stochData.criteria_winners.wald_maximin === row.strategy && <CheckCircle2 size={13} style={{ display: "inline", color: "#0d9488" }} />}</td>
                          <td>{usd(row.maximax)} {stochData.criteria_winners.maximax === row.strategy && <CheckCircle2 size={13} style={{ display: "inline", color: "#0d9488" }} />}</td>
                          <td>{usd(row.hurwicz)} {stochData.criteria_winners.hurwicz === row.strategy && <CheckCircle2 size={13} style={{ display: "inline", color: "#0d9488" }} />}</td>
                          <td>{usd(row.savage_max_regret)} {stochData.criteria_winners.savage_minimax_regret === row.strategy && <CheckCircle2 size={13} style={{ display: "inline", color: "#0d9488" }} />}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </>
      )}
    </div>
  );
}
