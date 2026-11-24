"use client";

import { FocusBanner } from "./FocusBanner";
import { ModuleGuide, ModuleRecovery } from "./ModuleGuide";
import { authenticatedFetch } from "../lib/api";
import {
  CHANGEOVER_TIME_PRESENT,
  MAINTENANCE_PROFILES,
  SETUP_COST_PER_LOT,
} from "../lib/operational-assumptions";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Clock3,
  Database,
  DollarSign,
  Gauge,
  PackageSearch,
  RefreshCw,
  ShieldCheck,
  TimerReset,
  TriangleAlert,
  Wrench,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type {
  MachineryNumeric,
  MachineryPlanningOverview,
} from "../lib/machinery-planning-types";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

function numeric(value: MachineryNumeric | null | undefined) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function number(value: MachineryNumeric | null | undefined, digits = 2) {
  return numeric(value).toLocaleString("es-PE", { maximumFractionDigits: digits });
}

function percent(value: MachineryNumeric | null | undefined) {
  return `${number(value)}%`;
}

function usd(value: MachineryNumeric | null | undefined) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(numeric(value));
}

function date(value: string) {
  return new Date(value).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

const statusLabels = { critical: "Crítica", high: "Alta", normal: "Normal", idle: "Sin carga" };
const riskLabels: Record<string, string> = { critical: "Crítico", elevated: "Elevado", moderate: "Moderado", low: "Bajo" };

type PlanningTab = "capacity" | "maintenance" | "durability" | "variables";

type MaintenanceStrategyItem = {
  strategy: "corrective" | "preventive" | "predictive";
  label: string;
  direct_maintenance_cost: number;
  corrective_repair_cost: number;
  unplanned_downtime: number;
  planned_downtime: number;
  breakdown_economic_loss: number;
  total_reliability_cost: number;
  avg_durability_pct: number;
  avg_reliability_pct: number;
  expected_failures: number;
};

type MachineMaintenanceRow = {
  machine_code: string;
  total_capacity: number;
  total_used: number;
  overtime_used: number;
  avg_utilization_pct: number;
  max_utilization_pct: number;
  changeover_count: number;
  changeover_time_total: number;
  changeover_capacity_pct: number;
  changeover_cost_total: number;
  wear_pct: number;
  remaining_durability_pct: number;
  reliability_pct: number;
  predicted_events: number;
  unplanned_downtime: number;
  mtbf: number;
  mttr: number;
  risk_score: number;
  risk_level: string;
  recommended_intervention_period: number | null;
  action_recommendation: string;
};

type MaintenanceAnalysisPayload = {
  maintenance_enabled: boolean;
  active_strategy: string;
  with_vs_without: {
    without_maintenance: MaintenanceStrategyItem;
    with_maintenance: MaintenanceStrategyItem;
    net_savings_usd: number;
    roi_pct: number;
    downtime_reduction_pct: number;
    durability_gain_pts: number;
  };
  milp_comparison?: {
    without: { strategy: string; margin: number; downtime_pct: number; program_cost: number };
    with: { strategy: string; margin: number; downtime_pct: number; program_cost: number };
    margin_gain_usd: number;
  };
  strategies: MaintenanceStrategyItem[];
  changeover_summary: {
    total_changeovers: number;
    total_changeover_time: number;
    changeover_capacity_pct: number;
    total_changeover_cost: number;
  };
  machines: MachineMaintenanceRow[];
  durability_trend: Array<{
    period: number;
    label: string;
    corrective_durability: number;
    preventive_durability: number;
    predictive_durability: number;
    corrective_reliability: number;
    predictive_reliability: number;
  }>;
  affecting_variables: Array<{
    variable: string;
    category: string;
    measured_exposure: string;
    severity: string;
    economic_impact: string;
    mitigation: string;
  }>;
};

export function MachineryPlanningModule() {
  const [activeTab, setActiveTab] = useState<PlanningTab>("capacity");
  const [data, setData] = useState<MachineryPlanningOverview | null>(null);
  const [maintData, setMaintData] = useState<MaintenanceAnalysisPayload | null>(null);
  const [selectedPeriod, setSelectedPeriod] = useState(1);
  const [selectedMachine, setSelectedMachine] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [maintLoading, setMaintLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Tunable Maintenance & Changeover parameters (synchronized defaults)
  const [maintEnabled, setMaintEnabled] = useState(true);
  const [strategy, setStrategy] = useState<"predictive" | "preventive" | "corrective">("predictive");
  const [changeoverTime, setChangeoverTime] = useState(String(CHANGEOVER_TIME_PRESENT));
  const [changeoverCost, setChangeoverCost] = useState(String(SETUP_COST_PER_LOT));
  const [prevCost, setPrevCost] = useState(String(MAINTENANCE_PROFILES.preventive.cost_per_machine));
  const [predCost, setPredCost] = useState(String(MAINTENANCE_PROFILES.predictive.cost_per_machine));
  const [corrCost, setCorrCost] = useState(String(MAINTENANCE_PROFILES.corrective.repair_cost_per_failure));
  const [baseDowntimeRate, setBaseDowntimeRate] = useState(String(MAINTENANCE_PROFILES.corrective.downtime_pct));

  const loadMaintenance = useCallback(async (runId: string) => {
    setMaintLoading(true);
    try {
      const qs = new URLSearchParams({
        run_id: runId,
        maintenance_enabled: String(maintEnabled),
        strategy,
        changeover_time: String(Math.max(0, Number(changeoverTime) || 0)),
        changeover_cost: String(Math.max(0, Number(changeoverCost) || 0)),
        preventive_cost_per_machine: String(Math.max(0, Number(prevCost) || 0)),
        predictive_cost_per_machine: String(Math.max(0, Number(predCost) || 0)),
        corrective_cost_per_event: String(Math.max(0, Number(corrCost) || 0)),
        base_downtime_rate_pct: String(Math.max(0, Math.min(60, Number(baseDowntimeRate) || 12))),
      });
      const res = await authenticatedFetch(`${apiBaseUrl}/machinery-planning/maintenance-analysis?${qs.toString()}`, { cache: "no-store" });
      if (res.ok) {
        setMaintData((await res.json()) as MaintenanceAnalysisPayload);
      }
    } finally {
      setMaintLoading(false);
    }
  }, [maintEnabled, strategy, changeoverTime, changeoverCost, prevCost, predCost, corrCost, baseDowntimeRate]);

  const loadPlanning = useCallback(async (runId?: string) => {
    setIsLoading(true);
    try {
      const query = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
      const response = await authenticatedFetch(`${apiBaseUrl}/machinery-planning/overview${query}`, { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo consultar la planificación de maquinaria.");
      const overview = payload as MachineryPlanningOverview;
      setData(overview);
      setSelectedPeriod((current) => overview.periods.includes(current) ? current : overview.periods[0] ?? 1);
      setSelectedMachine((current) => overview.machines.includes(current) ? current : overview.machine_summaries[0]?.machine_code ?? overview.machines[0] ?? "");
      setError(null);
      void loadMaintenance(overview.selected_run.id);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "No se pudo consultar la planificación de maquinaria.");
    } finally {
      setIsLoading(false);
    }
  }, [loadMaintenance]);

  useEffect(() => { loadPlanning(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const periodRows = useMemo(() => data?.machine_periods.filter((row) => row.period === selectedPeriod) ?? [], [data, selectedPeriod]);
  const machineRows = useMemo(() => data?.machine_periods.filter((row) => row.machine_code === selectedMachine).sort((a, b) => a.period - b.period) ?? [], [data, selectedMachine]);
  const machineSummary = data?.machine_summaries.find((row) => row.machine_code === selectedMachine);
  const productLoads = useMemo(() => data?.product_machine_loads.filter((row) => row.machine_code === selectedMachine).sort((a, b) => a.period - b.period || numeric(b.calculated_load) - numeric(a.calculated_load)) ?? [], [data, selectedMachine]);
  const bottlenecks = useMemo(() => [...(data?.machine_periods ?? [])].sort((a, b) => numeric(b.utilization_pct) - numeric(a.utilization_pct)).slice(0, 10), [data]);

  const periodChart = periodRows.map((row) => ({
    machine: row.machine_code,
    regular: numeric(row.regular_used),
    overtime: numeric(row.overtime_used),
    free: numeric(row.free_capacity),
  }));
  const machineChart = machineRows.map((row) => ({
    period: `P${row.period}`,
    utilization: numeric(row.utilization_pct),
    overtime: numeric(row.overtime_used),
  }));

  return (
    <div className="module-view machinery-planning-view">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">Módulo 06</p>
          <div className="module-title-row"><span><Clock3 size={23} /></span><h1>Planificación de maquinaria, mantenimiento y durabilidad</h1></div>
          <p>Evalúa capacidad regular/extra, mantenimiento predictivo/preventivo/correctivo, tiempos de cambio, desgaste y variables de riesgo.</p>
        </div>
        <span className="module-status available"><span className="connection-dot" />Operativo · Confiabilidad</span>
      </section>
      <ModuleGuide moduleId="planning" />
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
          <button type="button" onClick={() => loadPlanning(data.selected_run.id)} disabled={isLoading} aria-label="Actualizar módulo"><RefreshCw size={16} className={isLoading ? "is-spinning" : ""} /></button>
        </section>
      )}

      {error && <section className="resource-state error"><AlertTriangle size={24} /><div><strong>No se pudo abrir el módulo</strong><p>{error}</p></div><button type="button" onClick={() => loadPlanning()}>Reintentar</button></section>}
      {error && <ModuleRecovery needsPlan={true} />}
      {isLoading && !data && <section className="resource-state"><RefreshCw className="is-spinning" size={24} /><div><strong>Cargando planificación</strong><p>Buscando planes guardados y carga de máquinas.</p></div></section>}

      {data && (
        <>
          <section className="planning-run-selector">
            <div><p className="eyebrow">Plan de origen</p><strong>Plan de producción guardado</strong><small>Finalizada {data.selected_run.finished_at ? date(data.selected_run.finished_at) : date(data.selected_run.created_at)}</small></div>
            <label>Selecciona un plan
              <select value={data.selected_run.id} onChange={(event) => loadPlanning(event.target.value)} disabled={isLoading}>
                {data.available_runs.map((run) => <option value={run.id} key={run.id}>Escenario {run.scenario} · {run.contract_code} {percent(numeric(run.flexibility) * 100)} · {usd(run.objective_value)}</option>)}
              </select>
            </label>
          </section>

          <section className="resource-tabs" role="tablist" aria-label="Análisis de maquinaria">
            <button type="button" role="tab" aria-selected={activeTab === "capacity"} className={activeTab === "capacity" ? "active" : ""} onClick={() => setActiveTab("capacity")}><Gauge size={16} />Capacidad</button>
            <button type="button" role="tab" aria-selected={activeTab === "maintenance"} className={activeTab === "maintenance" ? "active" : ""} onClick={() => setActiveTab("maintenance")}><Wrench size={16} />Mantenimiento</button>
            <button type="button" role="tab" aria-selected={activeTab === "durability"} className={activeTab === "durability" ? "active" : ""} onClick={() => setActiveTab("durability")}><TimerReset size={16} />Cambio y durabilidad</button>
            <button type="button" role="tab" aria-selected={activeTab === "variables"} className={activeTab === "variables" ? "active" : ""} onClick={() => setActiveTab("variables")}><Activity size={16} />Variables de riesgo</button>
          </section>

          {activeTab === "capacity" && (
            <>
              <section className="resource-metric-grid planning-metrics">
                <PlanningMetric icon={<Gauge size={19} />} label="Capacidad utilizada en todo el plan" value={percent(data.summary.overall_utilization_pct)} detail={`Máximo ${percent(data.summary.max_utilization_pct)}`} />
                <PlanningMetric icon={<TimerReset size={19} />} label="Capacidad extra usada" value={number(data.summary.total_overtime_used)} detail={`${data.summary.machine_periods_with_overtime} casos de máquina y periodo`} />
                <PlanningMetric icon={<TriangleAlert size={19} />} label="Períodos de alta utilización" value={String(data.summary.critical_machine_period_count)} detail={`Máquina y periodo con uso ≥ ${percent(data.assumptions.critical_threshold_pct)}`} />
                <PlanningMetric icon={<DollarSign size={19} />} label="Costo de maquinaria" value={usd(data.summary.total_machine_cost)} detail="Regular + extraordinaria" />
              </section>

              <section className="planning-grid planning-overview-grid">
                <article className="planning-panel">
                  <div className="planning-heading"><div><p className="eyebrow">Distribución de capacidad</p><h2>Carga por máquina en el periodo {selectedPeriod}</h2></div><label>Periodo<select value={selectedPeriod} onChange={(event) => setSelectedPeriod(Number(event.target.value))}>{data.periods.map((period) => <option value={period} key={period}>Periodo {period}</option>)}</select></label></div>
                  <p className="planning-chart-help">Cada barra representa una máquina. Los colores muestran la capacidad utilizada y la que queda libre en este periodo.</p>
                  <div className="planning-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={periodChart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" />
                        <XAxis dataKey="machine" tick={{ fontSize: 12 }} />
                        <YAxis tick={{ fontSize: 12 }} />
                        <Tooltip formatter={(value) => number(value as number)} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar dataKey="regular" name="Uso regular" stackId="capacity" fill="#0f62fe" />
                        <Bar dataKey="overtime" name="Uso extra" stackId="capacity" fill="#d97706" />
                        <Bar dataKey="free" name="Capacidad libre" stackId="capacity" fill="#cbd5e1" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </article>

                <article className="planning-panel bottleneck-panel">
                  <div className="planning-heading"><div><p className="eyebrow">Prioridad operativa</p><h2>Mayores utilizaciones</h2></div><span>10 valores más altos</span></div>
                  <p className="planning-chart-help">Selecciona un caso para consultar esa máquina y periodo.</p>
                  <div className="bottleneck-list">
                    {bottlenecks.map((row) => (
                      <button type="button" key={`${row.machine_code}-${row.period}`} onClick={() => { setSelectedMachine(row.machine_code); setSelectedPeriod(row.period); }}>
                        <span className={`planning-status ${row.status}`}>{statusLabels[row.status]}</span>
                        <div><strong>{row.machine_code} · Periodo {row.period}</strong><small>{number(row.total_used)} usados · {number(row.free_capacity)} libres</small></div>
                        <b>{percent(row.utilization_pct)}</b>
                      </button>
                    ))}
                  </div>
                </article>
              </section>

              <section className="planning-panel period-detail">
                <div className="planning-heading"><div><p className="eyebrow">Detalle del periodo {selectedPeriod}</p><h2>Capacidad utilizada y disponible</h2></div><span>{periodRows.length} máquinas</span></div>
                <div className="resource-table planning-table">
                  <table>
                    <thead><tr><th scope="col">Máquina</th><th scope="col">Regular usada / capacidad</th><th scope="col">Extra usada / capacidad</th><th scope="col">Uso total</th><th scope="col">Capacidad libre</th><th scope="col">Utilización</th><th scope="col">Estado</th></tr></thead>
                    <tbody>{periodRows.map((row) => <tr key={row.machine_code}><td><button className="machine-link" type="button" onClick={() => setSelectedMachine(row.machine_code)}>{row.machine_code}</button></td><td>{number(row.regular_used)} / {number(row.regular_capacity)}</td><td>{number(row.overtime_used)} / {number(row.overtime_capacity)}</td><td>{number(row.total_used)}</td><td>{number(row.free_capacity)}</td><td><strong>{percent(row.utilization_pct)}</strong></td><td><span className={`planning-status ${row.status}`}>{statusLabels[row.status]}</span></td></tr>)}</tbody>
                  </table>
                </div>
              </section>

              <section className="planning-panel machine-detail-panel">
                <div className="planning-heading"><div><p className="eyebrow">Seguimiento por equipo</p><h2>Máquina {selectedMachine}</h2></div><label>Máquina<select value={selectedMachine} onChange={(event) => setSelectedMachine(event.target.value)}>{data.machines.map((machine) => <option value={machine} key={machine}>{machine}</option>)}</select></label></div>
                {machineSummary && <div className="machine-planning-summary"><article><small>Uso en todo el plan</small><strong>{percent(machineSummary.utilization_pct)}</strong></article><article><small>Pico por periodo</small><strong>{percent(machineSummary.max_period_utilization_pct)}</strong></article><article><small>Capacidad libre</small><strong>{number(machineSummary.total_free_capacity)}</strong></article><article><small>Uso extraordinario</small><strong>{number(machineSummary.overtime_used)}</strong></article><article><small>Costo modelado</small><strong>{usd(machineSummary.machine_cost)}</strong></article></div>}
                <div className="machine-planning-grid">
                  <div><p className="planning-chart-help">Porcentaje de capacidad utilizada por esta máquina en cada periodo.</p><div className="planning-chart machine-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={machineChart}><CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" /><XAxis dataKey="period" tick={{ fontSize: 12 }} /><YAxis domain={[0, 100]} tick={{ fontSize: 12 }} unit="%" /><Tooltip formatter={(value) => percent(value as number)} /><Line type="monotone" dataKey="utilization" name="Utilización" stroke="#0d9488" strokeWidth={2.2} dot={{ r: 3 }} /></LineChart></ResponsiveContainer></div></div>
                  <div className="product-loads"><div className="product-loads-heading"><PackageSearch size={17} /><div><strong>Productos que generan carga</strong><small>Producción × tiempo de proceso</small></div></div><div className="resource-table"><table><thead><tr><th scope="col">Periodo</th><th scope="col">Producto</th><th scope="col">Carga</th><th scope="col">Participación</th></tr></thead><tbody>{productLoads.map((row) => <tr key={`${row.period}-${row.product_code}`}><td>{row.period}</td><td><span className="table-code">{row.product_code}</span></td><td>{number(row.calculated_load)}</td><td>{percent(row.share_of_machine_load_pct)}</td></tr>)}</tbody></table></div></div>
                </div>
              </section>
            </>
          )}

          {activeTab === "maintenance" && maintData && (
            <>
              {maintData.milp_comparison && (
                <section className="pitch-banner" style={{ marginTop: 14 }}>
                  <p className="eyebrow">Impacto validado con el MILP (Capacidad neta + costo del programa)</p>
                  <h2>
                    Correctivo ({maintData.milp_comparison.without.downtime_pct}% paradas):{" "}
                    {usd(maintData.milp_comparison.without.margin)} vs.{" "}
                    {maintData.milp_comparison.with.strategy === "preventive" ? "Preventivo" : "Predictivo"} ({maintData.milp_comparison.with.downtime_pct}% paradas):{" "}
                    {usd(maintData.milp_comparison.with.margin)} · Ganancia MILP:{" "}
                    {maintData.milp_comparison.margin_gain_usd >= 0 ? "+" : ""}{usd(maintData.milp_comparison.margin_gain_usd)}
                  </h2>
                  <div className="pitch-cards">
                    <article className="pitch-card is-present">
                      <small>Sin mantenimiento (Correctivo · MILP)</small>
                      <strong>{usd(maintData.milp_comparison.without.margin)}</strong>
                      <span>Downtime {maintData.milp_comparison.without.downtime_pct}% · Costo programa {usd(maintData.milp_comparison.without.program_cost)}</span>
                    </article>
                    <article className="pitch-card is-optimized">
                      <small>Con mantenimiento ({maintData.milp_comparison.with.strategy} · MILP)</small>
                      <strong>{usd(maintData.milp_comparison.with.margin)}</strong>
                      <span>Downtime {maintData.milp_comparison.with.downtime_pct}% · Costo programa {usd(maintData.milp_comparison.with.program_cost)}</span>
                    </article>
                    <article className="pitch-card is-delta">
                      <small>Ganancia real validada en el optimizador</small>
                      <strong>{maintData.milp_comparison.margin_gain_usd >= 0 ? "+" : ""}{usd(maintData.milp_comparison.margin_gain_usd)}</strong>
                      <span>Recalculado con HiGHS sobre el mismo dataset</span>
                    </article>
                  </div>
                </section>
              )}

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading">
                  <div><p className="eyebrow">Decisión: ¿Con mantenimiento o sin mantenimiento?</p><h2>Análisis Predictivo, Preventivo y Correctivo</h2></div>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, minWidth: "auto" }}>
                    <input type="checkbox" checked={maintEnabled} onChange={(e) => setMaintEnabled(e.target.checked)} />
                    Aplicar mantenimiento activo
                  </label>
                </div>
                <div className="scenario-inputs">
                  <label>Estrategia evaluada
                    <select value={strategy} onChange={(e) => setStrategy(e.target.value as "predictive" | "preventive" | "corrective")}>
                      <option value="predictive">Predictivo (CBM por condición)</option>
                      <option value="preventive">Preventivo Programado</option>
                      <option value="corrective">Correctivo (Sin mantenimiento)</option>
                    </select>
                  </label>
                  <label>Costo preventivo / máq (USD)<input type="number" min="0" step="20" value={prevCost} onChange={(e) => setPrevCost(e.target.value)} /></label>
                  <label>Costo predictivo / máq (USD)<input type="number" min="0" step="20" value={predCost} onChange={(e) => setPredCost(e.target.value)} /></label>
                  <label>Costo correctivo / falla (USD)<input type="number" min="0" step="50" value={corrCost} onChange={(e) => setCorrCost(e.target.value)} /></label>
                  <label>Tasa base paradas (%)<input type="number" min="0" max="60" step="0.5" value={baseDowntimeRate} onChange={(e) => setBaseDowntimeRate(e.target.value)} /></label>
                </div>
                <button type="button" className="optimization-run-button" disabled={maintLoading} onClick={() => loadMaintenance(data.selected_run.id)}>
                  {maintLoading ? <RefreshCw size={16} className="is-spinning" /> : <Wrench size={16} />}
                  Actualizar análisis de mantenimiento
                </button>
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading">
                  <div>
                    <p className="eyebrow">Estimación técnica por máquina (índice)</p>
                    <h2>
                      Índice de confiabilidad · Sin mant.: {usd(maintData.with_vs_without.without_maintenance.total_reliability_cost)} vs.{" "}
                      Con mant.: {usd(maintData.with_vs_without.with_maintenance.total_reliability_cost)}
                    </h2>
                  </div>
                  <span>Índice técnico: {usd(maintData.with_vs_without.net_savings_usd)}</span>
                </div>
                <p className="planning-chart-help">
                  Estimación heurística por máquina basada en desgaste, MTBF y margen horario de capacidad; el impacto económico global del plan se valida arriba con el MILP.
                </p>
                <div className="resource-metric-grid" style={{ marginTop: 12 }}>
                  <PlanningMetric icon={<AlertTriangle size={19} />} label="Sin prevención (índice)" value={usd(maintData.with_vs_without.without_maintenance.total_reliability_cost)} detail={`${number(maintData.with_vs_without.without_maintenance.expected_failures, 1)} fallas est.`} />
                  <PlanningMetric icon={<Wrench size={19} />} label="Con mantenimiento (índice)" value={usd(maintData.with_vs_without.with_maintenance.total_reliability_cost)} detail={`-${number(maintData.with_vs_without.downtime_reduction_pct)}% paradas`} />
                  <PlanningMetric icon={<ShieldCheck size={19} />} label="Durabilidad ganada" value={`+${number(maintData.with_vs_without.durability_gain_pts)} pts`} detail={`ROI índice ${number(maintData.with_vs_without.roi_pct)}%`} />
                </div>
              </section>

              <section className="strategy-grid">
                {maintData.strategies.map((st) => (
                  <article key={st.strategy} className={`strategy-card ${maintData.active_strategy === st.strategy ? "is-active" : ""}`}>
                    <span className={`risk-badge ${st.strategy === "corrective" ? "critical" : st.strategy === "preventive" ? "moderate" : "low"}`}>
                      {st.strategy === "corrective" ? "Sin prevención" : st.strategy === "preventive" ? "Programado" : "Recomendado CBM"}
                    </span>
                    <h3>{st.label}</h3>
                    <dl>
                      <div><dt>Inversión mantenimiento</dt><dd>{usd(st.direct_maintenance_cost)}</dd></div>
                      <div><dt>Reparación correctiva</dt><dd>{usd(st.corrective_repair_cost)}</dd></div>
                      <div><dt>Pérdida por paradas</dt><dd>{usd(st.breakdown_economic_loss)}</dd></div>
                      <div><dt>Costo total confiabilidad</dt><dd>{usd(st.total_reliability_cost)}</dd></div>
                      <div><dt>Durabilidad promedio</dt><dd>{percent(st.avg_durability_pct)}</dd></div>
                      <div><dt>Confiabilidad Weibull</dt><dd>{percent(st.avg_reliability_pct)}</dd></div>
                    </dl>
                  </article>
                ))}
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Comparativa de costos por estrategia</p><h2>Desglose: Directo + Reparación + Pérdida por parada</h2></div><span>USD</span></div>
                <div className="planning-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={maintData.strategies}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" />
                      <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(val) => usd(val as number)} />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="direct_maintenance_cost" name="Costo mantenimiento" stackId="a" fill="#0f62fe" />
                      <Bar dataKey="corrective_repair_cost" name="Reparación correctiva" stackId="a" fill="#d97706" />
                      <Bar dataKey="breakdown_economic_loss" name="Pérdida económica por parada" stackId="a" fill="#e11d48" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Diagnóstico predictivo de los 14 equipos</p><h2>Agenda de intervención y riesgo por máquina</h2></div><span>{maintData.machines.length} equipos</span></div>
                <div className="resource-table planning-table" style={{ marginTop: 12 }}>
                  <table>
                    <thead><tr><th scope="col">Máquina</th><th scope="col">Riesgo</th><th scope="col">Durabilidad</th><th scope="col">Confiabilidad</th><th scope="col">Paradas est.</th><th scope="col">Mes sugerido</th><th scope="col">Acción predictiva / preventiva</th></tr></thead>
                    <tbody>
                      {maintData.machines.map((m) => (
                        <tr key={m.machine_code}>
                          <td><strong>{m.machine_code}</strong></td>
                          <td><span className={`risk-badge ${m.risk_level}`}>{riskLabels[m.risk_level] ?? m.risk_level} ({number(m.risk_score, 0)})</span></td>
                          <td>{percent(m.remaining_durability_pct)}<div className="durability-meter"><span style={{ width: `${Math.min(100, m.remaining_durability_pct)}%` }} /></div></td>
                          <td>{percent(m.reliability_pct)}</td>
                          <td>{number(m.unplanned_downtime, 0)}</td>
                          <td>{m.recommended_intervention_period ? `Periodo ${m.recommended_intervention_period}` : "—"}</td>
                          <td style={{ whiteSpace: "normal", minWidth: 260 }}>{m.action_recommendation}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {activeTab === "durability" && maintData && (
            <>
              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Parámetros de cambio de formato (Changeover)</p><h2>Configurar tiempo y costo por cambio de cable</h2></div><span>Setup</span></div>
                <div className="scenario-inputs">
                  <label>Tiempo de cambio por transición<input type="number" min="0" step="5" value={changeoverTime} onChange={(e) => setChangeoverTime(e.target.value)} /></label>
                  <label>Costo por cambio / setup (USD)<input type="number" min="0" step="10" value={changeoverCost} onChange={(e) => setChangeoverCost(e.target.value)} /></label>
                </div>
                <button type="button" className="optimization-run-button" disabled={maintLoading} onClick={() => loadMaintenance(data.selected_run.id)}>
                  Recalcular Tiempo de Cambio y Durabilidad
                </button>
              </section>

              <section className="resource-metric-grid">
                <PlanningMetric icon={<TimerReset size={19} />} label="Cambios de formato detectados" value={String(maintData.changeover_summary.total_changeovers)} detail="Transiciones de producto en 12 meses" />
                <PlanningMetric icon={<Clock3 size={19} />} label="Tiempo total en cambios" value={number(maintData.changeover_summary.total_changeover_time, 0)} detail={`${percent(maintData.changeover_summary.changeover_capacity_pct)} de la capacidad`} />
                <PlanningMetric icon={<DollarSign size={19} />} label="Costo acumulado de setup" value={usd(maintData.changeover_summary.total_changeover_cost)} detail="Impacto por alternancia de lotes" />
                <PlanningMetric icon={<ShieldCheck size={19} />} label="Durabilidad media de flota" value={percent(maintData.with_vs_without.with_maintenance.avg_durability_pct)} detail={`Sin mant.: ${percent(maintData.with_vs_without.without_maintenance.avg_durability_pct)}`} />
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Degradación física en el horizonte P1–P12</p><h2>Curva de durabilidad restante según mantenimiento</h2></div><span>% vida útil</span></div>
                <div className="planning-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={maintData.durability_trend}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" />
                      <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                      <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(val) => `${number(val as number)}%`} />
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                      <Line type="monotone" dataKey="predictive_durability" name="Durabilidad Predictivo" stroke="#0d9488" strokeWidth={2.5} dot={{ r: 3 }} />
                      <Line type="monotone" dataKey="preventive_durability" name="Durabilidad Preventivo" stroke="#0f62fe" strokeWidth={2.2} dot={{ r: 3 }} />
                      <Line type="monotone" dataKey="corrective_durability" name="Sin mantenimiento (Correctivo)" stroke="#e11d48" strokeWidth={2.2} strokeDasharray="5 4" dot={{ r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="planning-panel" style={{ marginTop: 14 }}>
                <div className="planning-heading"><div><p className="eyebrow">Detalle de cambios y confiabilidad</p><h2>Tiempo de cambio, MTBF, MTTR y desgaste por equipo</h2></div><span>14 máquinas</span></div>
                <div className="resource-table planning-table" style={{ marginTop: 12 }}>
                  <table>
                    <thead><tr><th scope="col">Máquina</th><th scope="col">Cambios</th><th scope="col">Tiempo cambio</th><th scope="col">% Cap. cambio</th><th scope="col">Costo cambio</th><th scope="col">Desgaste</th><th scope="col">MTBF</th><th scope="col">MTTR</th></tr></thead>
                    <tbody>
                      {maintData.machines.map((m) => (
                        <tr key={m.machine_code}>
                          <td><strong>{m.machine_code}</strong></td>
                          <td>{m.changeover_count}</td>
                          <td>{number(m.changeover_time_total, 0)}</td>
                          <td>{percent(m.changeover_capacity_pct)}</td>
                          <td>{usd(m.changeover_cost_total)}</td>
                          <td>{percent(m.wear_pct)}</td>
                          <td>{number(m.mtbf, 0)}</td>
                          <td>{number(m.mttr, 0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {activeTab === "variables" && maintData && (
            <section className="planning-panel" style={{ marginTop: 14 }}>
              <div className="planning-heading"><div><p className="eyebrow">Diagnóstico sistémico de la planta</p><h2>Variables que pueden llegar a afectar la operación</h2></div><span>8 factores clave</span></div>
              <p className="planning-chart-help">Resumen de todas las variables operativas, comerciales y físicas medidas directamente sobre el plan seleccionado.</p>
              <div className="resource-table planning-table" style={{ marginTop: 14 }}>
                <table>
                  <thead><tr><th scope="col">Variable operativa</th><th scope="col">Categoría</th><th scope="col">Exposición medida</th><th scope="col">Severidad</th><th scope="col">Mecanismo de impacto económico</th><th scope="col">Mitigación recomendada</th></tr></thead>
                  <tbody>
                    {maintData.affecting_variables.map((v) => (
                      <tr key={v.variable}>
                        <td style={{ whiteSpace: "normal", minWidth: 190 }}><strong>{v.variable}</strong></td>
                        <td>{v.category}</td>
                        <td style={{ whiteSpace: "normal", minWidth: 180 }}>{v.measured_exposure}</td>
                        <td><span className={`risk-badge ${v.severity}`}>{v.severity}</span></td>
                        <td style={{ whiteSpace: "normal", minWidth: 220 }}>{v.economic_impact}</td>
                        <td style={{ whiteSpace: "normal", minWidth: 220 }}>{v.mitigation}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section className="data-caveat planning-caveat" style={{ marginTop: 14 }}>
            <AlertTriangle size={18} />
            <div>
              <strong>Planificación agregada y análisis de confiabilidad</strong>
              <p>La carga proviene del plan óptimo del Módulo 05. Las curvas de desgaste Weibull, mantenimiento y tiempos de cambio son modelos analíticos parametrizables sobre dichas cargas. {data.assumptions.source_unit_rule}</p>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function PlanningMetric({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: string; detail: string }) {
  return <article><span className="resource-metric-icon planning">{icon}</span><div><small>{label}</small><strong>{value}</strong><p>{detail}</p></div></article>;
}
