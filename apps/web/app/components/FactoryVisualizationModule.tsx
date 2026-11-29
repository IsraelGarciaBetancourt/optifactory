"use client";

import { ModuleRecovery } from "./ModuleRecovery";

import dynamic from "next/dynamic";
import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Box, Pause, Play, RotateCcw, Scale, Square } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import {
  compareIntegralPlansSimulation,
  compareIsolatedPolicySimulation,
  comparePresentVsOptimizedSimulation,
  computeSimulationKpis,
  FactorySimulation,
  type IntegralPlanComparisonReport,
  type IsolatedPolicyComparisonReport,
  type PlanScheduleValidation,
  type PresentVsOptimizedSimulationReport,
  type SimulationConfig,
  type SimulationInterval,
  type SimulationSnapshot,
  type TransferEvent,
} from "../lib/factory-simulation";
import { CHANGEOVER_TIME_IMPROVED, CHANGEOVER_TIME_PRESENT, SETUP_COST_PER_LOT } from "../lib/operational-assumptions";
import { formatHours, secondsPerHour } from "../lib/project-units";
import type { ProductionResourcesOverview } from "../lib/production-resources-types";
import type { OptimizationRunDetail, ProductionOptimizationOverview } from "../lib/production-optimization-types";
import type { CameraPreset, SceneMachine } from "./factory-3d/FactoryScene";
import { SimulationGantt } from "./factory-3d/SimulationGantt";
import { SimulationSetup } from "./factory-3d/SimulationSetup";

const FactoryScene = dynamic(() => import("./factory-3d/FactoryScene"), { ssr: false, loading: () => <div className="factory-3d-loading">Preparando la fábrica 3D…</div> });
const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
const format = (value: number | string) => Number(value).toLocaleString("es-PE", { maximumFractionDigits: 2 });
const usd = (value: number | string) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(Number(value));

class SceneErrorBoundary extends Component<{ children: ReactNode; onRetry: () => void }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? (
      <div className="factory-3d-fallback" style={{ flexDirection: "column", gap: 12 }}>
        <p style={{ margin: 0 }}>No se pudo cargar la escena 3D. Puedes reintentar o consultar las máquinas en la lista.</p>
        <button type="button" className="secondary-action" onClick={() => { this.setState({ failed: false }); this.props.onRetry(); }}>
          Reintentar vista 3D
        </button>
      </div>
    ) : this.props.children;
  }
}

type SimMode = "optimized" | "present";
type ComparisonKind = "integral" | "isolated";

type MonthlyCommercialSummary = {
  period: number;
  total_production: number;
  contract_demand: number;
  contract_delivered: number;
  contract_shortage: number;
  optional_sales: number;
  ending_inventory: number;
  period_revenue: number;
  period_cost: number;
  period_margin: number;
  schedule?: {
    horizon: number;
    completion: number;
    completed_within_horizon?: boolean;
    finished_within_horizon?: number;
    overrun_seconds?: number;
    config: SimulationConfig | null;
    setup_cost: number;
    repair_cost?: number;
    breakdowns?: number;
    changeovers?: number;
  } | null;
};

type PrincipalMonthlyPair = {
  beforeByPeriod: Record<number, MonthlyCommercialSummary>;
  afterByPeriod: Record<number, MonthlyCommercialSummary>;
  comparabilityNote: string;
};

const signedFmt = (v: number) => `${v >= 0 ? "+" : ""}${format(v)}`;
const signedUsdFmt = (v: number) => `${v >= 0 ? "+" : ""}${usd(v)}`;
const policyModeLabel = (mode?: string) =>
  mode === "corrective" ? "Correctivo" : mode === "preventive" ? "Preventivo" : mode === "predictive" ? "Predictivo" : "Sin mantenimiento";

export function FactoryVisualizationModule() {
  const [resources, setResources] = useState<ProductionResourcesOverview | null>(null);
  const [overview, setOverview] = useState<ProductionOptimizationOverview | null>(null);
  const [runId, setRunId] = useState("");
  const [run, setRun] = useState<OptimizationRunDetail | null>(null);
  const [principalMonthly, setPrincipalMonthly] = useState<PrincipalMonthlyPair | null>(null);
  const [comparisonKind, setComparisonKind] = useState<ComparisonKind>("integral");
  const [integralReport, setIntegralReport] = useState<IntegralPlanComparisonReport | null>(null);
  const [isolatedReport, setIsolatedReport] = useState<IsolatedPolicyComparisonReport | null>(null);
  const [product, setProduct] = useState("");
  const [period, setPeriod] = useState(0);
  const [machine, setMachine] = useState("");
  const [error, setError] = useState("");
  const [runError, setRunError] = useState("");
  const [overviewError, setOverviewError] = useState("");
  const [sceneKey, setSceneKey] = useState(0);
  const [cameraPreset, setCameraPreset] = useState<CameraPreset>("iso");
  const [cameraTrigger, setCameraTrigger] = useState(0);
  const engine = useRef<FactorySimulation | null>(null);
  const [simMode, setSimMode] = useState<SimMode>("optimized");
  const [baseConfig, setBaseConfig] = useState<SimulationConfig | null>(null);
  const [config, setConfig] = useState<SimulationConfig | null>(null);
  const [snapshot, setSnapshot] = useState<SimulationSnapshot | null>(null);
  const [liveTimeline, setLiveTimeline] = useState<SimulationInterval[]>([]);
  const [liveLeadTimes, setLiveLeadTimes] = useState<number[]>([]);
  const [comparison, setComparison] = useState<PresentVsOptimizedSimulationReport | null>(null);
  const [transfers, setTransfers] = useState<TransferEvent[]>([]);
  const [playing, setPlaying] = useState(false);
  const [playbackDuration, setPlaybackDuration] = useState(60);
  const [validation, setValidation] = useState<PlanScheduleValidation | null>(null);
  const activeBeforeMakespan =
    comparisonKind === "integral" && integralReport
      ? integralReport.before.makespan
      : comparisonKind === "isolated" && isolatedReport
        ? isolatedReport.baseline.metrics.makespan
        : comparison?.present.makespan ?? 0;
  const activeAfterMakespan =
    comparisonKind === "integral" && integralReport
      ? integralReport.after.makespan
      : comparisonKind === "isolated" && isolatedReport
        ? isolatedReport.alternative.metrics.makespan
        : comparison?.optimized.makespan ?? 0;
  const simulatedDuration = simMode === "present" ? activeBeforeMakespan : activeAfterMakespan;
  const overrun = validation ? Math.max(0, simulatedDuration - validation.horizon) : 0;
  const durationDifference = activeAfterMakespan - activeBeforeMakespan;
  const durationDifferencePct = activeBeforeMakespan ? durationDifference / activeBeforeMakespan * 100 : 0;

  useEffect(() => {
    let alive = true;
    async function load() {
      const [resourceResponse, runResponse] = await Promise.all([
        authenticatedFetch(`${api}/production-resources/overview`, { cache: "no-store" }),
        authenticatedFetch(`${api}/production-optimization/overview`, { cache: "no-store" }).catch(() => null),
      ]);
      if (!resourceResponse.ok) throw new Error("No se pudo cargar el catálogo del dataset activo.");
      const data = await resourceResponse.json() as ProductionResourcesOverview;
      const runs = runResponse?.ok ? await runResponse.json().catch(() => null) as ProductionOptimizationOverview | null : null;
      if (!alive) return;
      setResources(data); setOverview(runs);
      if (!runs) setOverviewError("No se pudieron cargar las ejecuciones de referencia; puedes usar los datos de simulación del dataset.");
      setProduct(data.products[0]?.product_code ?? ""); setPeriod(data.periods[0] ?? 0);
      setRunId(runs?.recent_runs.find((item) => item.status === "succeeded" && item.dataset_id === data.dataset.id)?.id ?? "");
      setMachine(data.machines[0]?.machine_code ?? "");
    }
    load().catch((e) => { if (alive) setError(e instanceof Error ? e.message : "No se pudo cargar la fábrica."); });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    let alive = true;
    setRun(null); setRunError(""); setPrincipalMonthly(null);
    if (runId) {
      Promise.all([
        authenticatedFetch(`${api}/production-optimization/runs/${runId}`, { cache: "no-store" })
          .then(async (response) => { if (!response.ok) throw new Error("No se pudo consultar la ejecución seleccionada."); return response.json() as Promise<OptimizationRunDetail>; }),
        authenticatedFetch(`${api}/production-optimization/runs/${runId}/before-after`, { cache: "no-store" })
          .then(async (response) => (response.ok ? response.json() : null))
          .catch(() => null),
      ])
        .then(([data, baPayload]) => {
          if (!alive) return;
          setRun(data);
          const pc = baPayload?.principal_comparison;
          if (pc?.before_reference?.monthly_plans && pc?.after_principal?.monthly_plans) {
            setPrincipalMonthly({
              beforeByPeriod: Object.fromEntries((pc.before_reference.monthly_plans as MonthlyCommercialSummary[]).map((m) => [m.period, m])),
              afterByPeriod: Object.fromEntries((pc.after_principal.monthly_plans as MonthlyCommercialSummary[]).map((m) => [m.period, m])),
              comparabilityNote: pc.comparability?.note ?? "",
            });
          }
          const firstActive = data.product_plans.find((item) => Number(item.production) > 1e-6)?.period;
          if (firstActive !== undefined) {
            setPeriod((current) => {
              const curHasProd = data.product_plans.some((item) => item.period === current && Number(item.production) > 1e-6);
              return curHasProd ? current : firstActive;
            });
          }
        })
        .catch((e: unknown) => { if (alive) setRunError(e instanceof Error ? e.message : "No se pudo consultar la ejecución."); });
    }
    return () => { alive = false; };
  }, [runId]);

  useEffect(() => {
    if (!playing) return;
    let previous = performance.now();
    const timer = window.setInterval(() => {
      const now = performance.now();
      const delta = Math.max(0, (now - previous) / 1000) * (Math.max(simulatedDuration, 1) / playbackDuration);
      previous = now;
      if (!engine.current) return;
      const next = engine.current.advance(delta);
      setTransfers(engine.current.drainTransfers());
      setLiveTimeline(engine.current.getTimeline());
      setLiveLeadTimes(engine.current.getLeadTimes());
      setSnapshot(next);
      if (next.complete || next.blocked) setPlaying(false);
    }, 100);
    return () => window.clearInterval(timer);
  }, [playing, playbackDuration, simulatedDuration]);

  function launchConfig(activeCfg: SimulationConfig, rawBase: SimulationConfig, checked: PlanScheduleValidation) {
    const instance = new FactorySimulation(activeCfg);
    engine.current = instance;
    const initial = instance.snapshot();
    setTransfers(instance.drainTransfers());
    setLiveTimeline(instance.getTimeline());
    setLiveLeadTimes(instance.getLeadTimes());
    setValidation(checked);
    setBaseConfig(rawBase);
    setConfig(activeCfg);
    setSnapshot(initial);
    setPlaying(!initial.complete && !initial.blocked);
  }

  function resolveActiveConfig(
    mode: SimMode,
    kind: ComparisonKind,
    rep: PresentVsOptimizedSimulationReport | null,
    intRep: IntegralPlanComparisonReport | null,
    isoRep: IsolatedPolicyComparisonReport | null,
  ): SimulationConfig | null {
    if (kind === "integral" && intRep) {
      return mode === "present" ? intRep.beforeConfig : intRep.afterConfig;
    }
    if (kind === "isolated" && isoRep) {
      return mode === "present" ? isoRep.baseline.config : isoRep.alternative.config;
    }
    if (rep) {
      return mode === "present" ? rep.presentConfig : rep.optimizedConfig;
    }
    return null;
  }

  function startSimulation(next: SimulationConfig, checked: PlanScheduleValidation, report: PresentVsOptimizedSimulationReport) {
    const setupRate = Number((validRun?.input_snapshot.model_options as { setup_cost_per_lot?: string | number } | undefined)?.setup_cost_per_lot ?? SETUP_COST_PER_LOT);
    const refMonth = principalMonthly?.beforeByPeriod[period];
    let nextIntegral: IntegralPlanComparisonReport | null = null;
    if (refMonth?.schedule?.config && savedSchedule?.config) {
      nextIntegral = compareIntegralPlansSimulation(refMonth.schedule.config, savedSchedule.config, checked.horizon, {
        setupRate,
        beforeSetupCost: refMonth.schedule.setup_cost,
        afterSetupCost: savedSchedule.setup_cost,
      });
    }
    const nextIsolated = compareIsolatedPolicySimulation(
      report.optimizedConfig,
      checked.horizon,
      { label: "Correctivo + 4 h", maintenanceMode: "corrective", changeoverTime: CHANGEOVER_TIME_PRESENT },
      { label: "Predictivo + SMED 2 h", maintenanceMode: "predictive", changeoverTime: CHANGEOVER_TIME_IMPROVED },
      setupRate,
    );
    const effectiveKind: ComparisonKind = nextIntegral ? comparisonKind : "isolated";
    setComparisonKind(effectiveKind);
    setComparison(report);
    setIntegralReport(nextIntegral);
    setIsolatedReport(nextIsolated);
    const activeCfg = resolveActiveConfig(simMode, effectiveKind, report, nextIntegral, nextIsolated) ?? report.optimizedConfig;
    launchConfig(activeCfg, next, checked);
  }

  function switchSimMode(nextMode: SimMode) {
    setSimMode(nextMode);
    if (baseConfig && validation) {
      const activeCfg = resolveActiveConfig(nextMode, comparisonKind, comparison, integralReport, isolatedReport);
      if (activeCfg) launchConfig(activeCfg, baseConfig, validation);
    }
  }

  function switchComparisonKind(nextKind: ComparisonKind) {
    setComparisonKind(nextKind);
    if (baseConfig && validation) {
      const activeCfg = resolveActiveConfig(simMode, nextKind, comparison, integralReport, isolatedReport);
      if (activeCfg) launchConfig(activeCfg, baseConfig, validation);
    }
  }

  function advanceSimulation() {
    if (!engine.current || !validation) return;
    setPlaying(false);
    setSnapshot(engine.current.advance(validation.horizon / 10));
    setLiveTimeline(engine.current.getTimeline());
    setLiveLeadTimes(engine.current.getLeadTimes());
    setTransfers(engine.current.drainTransfers());
  }

  function resetSimulation() {
    setPlaying(false);
    engine.current = null;
    setSnapshot(null);
    setLiveTimeline([]);
    setLiveLeadTimes([]);
    setConfig(null);
    setBaseConfig(null);
    setComparison(null);
    setIntegralReport(null);
    setIsolatedReport(null);
    setTransfers([]);
    setValidation(null);
  }

  const validRun = run?.dataset_id === resources?.dataset.id ? run : null;
  const runOptions = validRun?.input_snapshot.model_options as { changeover_time_per_lot?: string | number } | undefined;
  const sceneMachines = useMemo<SceneMachine[]>(() => {
    if (!resources) return [];
    const associated = new Set(config ? config.products.flatMap((p) => p.operations.map((op) => op.machine)) : resources.products.find((item) => item.product_code === product)?.machines.map((item) => item.machine_code) ?? []);
    return [...resources.machines].sort((a, b) => a.machine_code.localeCompare(b.machine_code, undefined, { numeric: true })).map((item) => {
      const plan = validRun?.machine_plans.find((entry) => entry.machine_code === item.machine_code && entry.period === period);
      const utilization = plan ? Number(plan.utilization_pct) : null;
      return { code: item.machine_code, associated: associated.has(item.machine_code), utilization: utilization !== null && Number.isFinite(utilization) ? utilization : null };
    });
  }, [resources, product, validRun, period, config]);

  const planned = useMemo(() => Object.fromEntries((validRun?.product_plans ?? []).filter((item) => item.period === period).map((item) => [item.product_code, Number(item.production)])), [validRun, period]);
  const savedSchedule = validRun?.input_snapshot.production_schedule?.find((item) => item.period === period);
  const hasProductionInPeriod = useMemo(() => Object.values(planned).some((val) => val > 1e-6), [planned]);
  const liveKpis = useMemo(
    () => (snapshot ? computeSimulationKpis(liveTimeline, liveLeadTimes, snapshot.time, snapshot.finishedQuantity) : null),
    [snapshot, liveTimeline, liveLeadTimes],
  );
  const selectedMachine = resources?.machines.find((item) => item.machine_code === machine);
  const selectedPlan = validRun?.machine_plans.find((item) => item.machine_code === machine && item.period === period);
  const simMachine = snapshot?.machines[machine];
  const simulationProgress = snapshot?.complete
    ? 100
    : Math.min(100, (snapshot?.time ?? 0) / Math.max(simulatedDuration, 1) * 100);
  const busy = snapshot ? Object.values(snapshot.machines).filter((item) => item.processing).length : 0;
  const expectedLots = config?.products.reduce((sum, item) => sum + Math.ceil(item.quantity / item.batchSize), 0) ?? 0;
  const expectedQuantity = config?.products.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  const selectedProducts = config?.products.filter((item) => item.operations.some((op) => op.machine === machine)).map((item) => item.code) ?? [];
  const waiting = snapshot ? Object.values(snapshot.machines).reduce((sum, item) => sum + item.queue.length, 0) : 0;

  return (
    <div className="module-view factory-module">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">Módulo 09</p>
          <div className="module-title-row"><span><Box size={23} /></span><h1>Simulador 3D de fábrica (Antes vs. Ahora)</h1></div>
          <p>Explora en 3D el flujo de lotes, tiempos de cambio, paradas por mantenimiento y desgaste entre el presente y el plan optimizado.</p>
        </div>
        <span className="module-status available"><span className="connection-dot" />3D DES + Mantenimiento</span>
      </section>

      {(error || overviewError || runError) && <section className="resource-state error" role="alert">{error || overviewError || runError}</section>}
      {!resources && !error && <section className="resource-state">Cargando el catálogo de la fábrica…</section>}

      {resources && (
        <>
          <section className="optimization-panel factory-context">
            <div className="factory-context-heading">
              <div><p className="eyebrow">Paso 1 · Elige el plan y modo operativo</p><h2>Elige el plan que quieres representar</h2><p>Se simula la producción del mes seleccionado. El plan abarca {resources.periods.length} meses.</p></div>
              <span>{resources.machines.length} máquinas en el catálogo</span>
            </div>
            <div className="factory-controls">
              <label>Mes del plan<select disabled={Boolean(snapshot)} value={period} onChange={(e) => setPeriod(Number(e.target.value))}>{resources.periods.map((item) => <option key={item} value={item}>Mes {item}</option>)}</select></label>
              <label>Plan de producción<select disabled={Boolean(snapshot)} value={runId} onChange={(e) => setRunId(e.target.value)}><option value="">Selecciona un plan</option>{overview?.recent_runs.filter((item) => item.status === "succeeded" && item.dataset_id === resources.dataset.id).map((item) => <option key={item.id} value={item.id}>Escenario {item.scenario} · {item.id.slice(0, 8)} · {new Date(item.created_at).toLocaleString("es-PE")}</option>)}</select></label>
              <label>
                Tipo de comparación 3D
                <select value={comparisonKind} onChange={(e) => switchComparisonKind(e.target.value as ComparisonKind)}>
                  <option value="integral">Comparación Integral (Antes: Referencia L4L/FIFO vs. Después: Corrida principal)</option>
                  <option value="isolated">Modo Aislado de Política (Mismo plan, orden y lotes: Mantenimiento / SMED)</option>
                </select>
              </label>
              <label>
                Escenario en escena 3D
                <select value={simMode} onChange={(e) => switchSimMode(e.target.value as SimMode)}>
                  <option value="optimized">
                    {comparisonKind === "integral"
                      ? "Después · Secuencia guardada de la corrida principal (M05)"
                      : "Política alternativa · Predictivo + SMED 2 h (plan congelado)"}
                  </option>
                  <option value="present">
                    {comparisonKind === "integral"
                      ? "Antes · Referencia académica independiente (L4L / despacho FIFO)"
                      : "Política base · Correctivo + cambio 4 h (plan congelado)"}
                  </option>
                </select>
              </label>
            </div>
            <p className="factory-hint">Duración simulada y ventana operativa en horas. {snapshot ? "Puedes cambiar el modo Antes/Ahora para comparar comportamientos." : "Las cantidades deben coincidir con el plan."}</p>
          </section>

          {validRun ? (
            hasProductionInPeriod ? (
              savedSchedule?.config ? (
                <section className="optimization-panel">
                  <h2>Secuencia guardada del Mes {period}</h2>
                  <p>Duración verificada de {formatHours(savedSchedule.completion)} · ventana de {formatHours(savedSchedule.horizon)}.</p>
                  <button type="button" className="optimization-run-button" disabled={Boolean(snapshot)} onClick={() => {
                    const config = savedSchedule.config;
                    if (!config) return;
                    const report = comparePresentVsOptimizedSimulation(config, savedSchedule.horizon, { config, setupCost: savedSchedule.setup_cost });
                    startSimulation(config, { strategy: "guardada", horizon: savedSchedule.horizon, completion: savedSchedule.completion }, report);
                  }}>Reproducir secuencia del plan</button>
                </section>
              ) : <SimulationSetup
                key={`${resources.dataset.id}:${runId}:${period}`}
                products={resources.products}
                imported={resources.simulation}
                selected={product}
                onSelected={setProduct}
                locked={Boolean(snapshot)}
                planned={planned}
                machinePlan={validRun.machine_plans.filter((item) => item.period === period)}
                plannedSetupTime={Number(runOptions?.changeover_time_per_lot ?? 0)}
                onStart={startSimulation}
              />
            ) : (
              <section className="factory-next-step">
                <strong>El plan no produce en este periodo; elige otro</strong>
                <p>En el periodo {period} toda la producción planificada es cero (demanda atendida con inventario previo). Selecciona arriba un periodo activo.</p>
              </section>
            )
          ) : (
            <section className="factory-next-step"><strong>Selecciona un plan para continuar</strong><p>Si aún no tienes uno, ejecuta la optimización en el módulo 05.</p></section>
          )}

          {comparison && (
            <section className="sim-compare-strip" aria-label="Comparativo directo Antes vs Ahora en simulador 3D">
              <article>
                <small><Scale size={14} style={{ display: "inline" }} /> Antes · Correctivo + cambio de {formatHours(CHANGEOVER_TIME_PRESENT)}</small>
                <strong style={{ display: "block", fontSize: 18, margin: "6px 0", color: "#b91c3c" }}>{formatHours(comparison.present.makespan)}</strong>
                <p style={{ margin: 0, fontSize: 12, color: "#4b5f79" }}>
                  {comparison.present.exceedsHorizonPct > 0
                    ? `Antes excede la ventana en ${format(comparison.present.exceedsHorizonPct)} % · `
                    : "Cumple dentro de la ventana · "}
                  {comparison.present.breakdowns} fallas ({formatHours(comparison.present.downtime)}-máquina) · {comparison.present.changeovers} cambios · Durabilidad {format(comparison.present.avgDurabilityPct)}% · Costo {usd(comparison.present.estimatedOperationalCost)}
                </p>
              </article>
              <article>
                <small>{savedSchedule ? "Ahora · Secuencia y condiciones del Modelo 05" : `Ahora · Predictivo + cambio de ${formatHours(CHANGEOVER_TIME_IMPROVED)}`}</small>
                <strong style={{ display: "block", fontSize: 18, margin: "6px 0", color: "#0f62fe" }}>{formatHours(comparison.optimized.makespan)}</strong>
                <p style={{ margin: 0, fontSize: 12, color: "#4b5f79" }}>
                  {comparison.optimized.exceedsHorizonPct > 0
                    ? `Excede la ventana en ${format(comparison.optimized.exceedsHorizonPct)} % · `
                    : "Cumple dentro de la ventana · "}
                  {comparison.optimized.breakdowns} fallas ({formatHours(comparison.optimized.downtime)}-máquina) · {comparison.optimized.changeovers} cambios · Durabilidad {format(comparison.optimized.avgDurabilityPct)}% · Costo {usd(comparison.optimized.estimatedOperationalCost)}
                </p>
              </article>
              <article style={{ background: "linear-gradient(145deg, rgba(235,251,248,0.92), rgba(240,248,255,0.9))" }}>
                <small>Diferencia de costo estimado</small>
                <strong style={{ display: "block", fontSize: 18, margin: "6px 0", color: "#0d9488" }}>
                  {comparison.savings.costSaved >= 0 ? "+" : ""}{usd(comparison.savings.costSaved)} ({format(comparison.savings.costSavedPct)}%)
                </strong>
                <p style={{ margin: 0, fontSize: 12, color: "#4b5f79" }}>
                  Variación de duración: {formatHours(durationDifference)} ({format(durationDifferencePct)}%) · {comparison.savings.breakdownsAvoided} fallas evitadas · +{format(comparison.savings.durabilityGainPct)} pts durabilidad
                </p>
              </article>
            </section>
          )}

          <section className="optimization-panel factory-sim-dashboard">
            <div className="factory-sim-dashboard-head">
              <div>
                <p className="eyebrow">Paso 3 · Observa el resultado ({simMode === "present" ? "Modo Antes / Presente" : "Modo Ahora / Optimizado"})</p>
                <h2>Estado de la simulación</h2>
                <p>{snapshot?.complete ? "Simulación completada" : snapshot?.blocked ? "Detenida por falta de material" : playing ? "Simulación en marcha" : snapshot ? "Simulación pausada" : "Configura y comienza para ver la producción"}</p>
              </div>
              <div className="factory-stage-actions">
                {snapshot && !snapshot.complete && !snapshot.blocked && <button type="button" onClick={() => setPlaying(!playing)}>{playing ? <Pause size={15} /> : <Play size={15} />}{playing ? "Pausar" : "Continuar"}</button>}
                {snapshot && !snapshot.complete && !snapshot.blocked && <button type="button" onClick={advanceSimulation}>Avanzar 10 % de la ventana</button>}
                {snapshot && <button type="button" onClick={resetSimulation}><Square size={14} />Terminar y configurar de nuevo</button>}
                <label className="factory-speed">Duración de la animación<select value={playbackDuration} onChange={(e) => setPlaybackDuration(Number(e.target.value))}><option value={30}>30 segundos</option><option value={60}>1 minuto</option><option value={120}>2 minutos</option><option value={300}>5 minutos</option></select></label>
              </div>
            </div>

            {validation && (
              <details className={overrun > 0.01 ? "factory-material-warning" : "factory-validation"}>
                <summary>{overrun > 0.01
                  ? `El modo seleccionado excede la ventana en ${formatHours(overrun)}`
                  : "El modo seleccionado cabe en la ventana simulada"}</summary>
                <p>{validation.strategy === "guardada" ? `El Modelo 05 verificó la secuencia en ${formatHours(validation.completion)} con los cambios y paradas configurados.` : `Secuencia ${validation.strategy}. La secuencia base termina en ${formatHours(validation.completion)} antes de simular cambios y paradas.`} Ambos modos usan las mismas cantidades, rutas y llegadas.</p>
              </details>
            )}

            <div className="factory-sim-metrics">
              <div><small>Avance de la simulación</small><strong>{format(simulationProgress)} %</strong><span>{formatHours(snapshot?.time ?? 0)} simuladas{validation ? ` · ventana de ${formatHours(validation.horizon)}` : ""}</span></div>
              <div><small>Lotes terminados</small><strong>{snapshot?.finished ?? 0}{config ? ` / ${expectedLots}` : ""}</strong><span>{format(snapshot?.finishedQuantity ?? 0)}{config ? ` / ${format(expectedQuantity)}` : ""} m</span></div>
              <div><small>Máquinas ocupadas / Cola</small><strong>{busy} / {waiting}</strong><span>Lotes ingresados: {snapshot?.arrived ?? 0}</span></div>
              <div><small>Cambios de formato</small><strong>{snapshot?.totalChangeovers ?? 0}</strong><span>{formatHours(snapshot?.totalChangeoverTime ?? 0)}-máquina acumuladas</span></div>
              <div><small>Fallas / Durabilidad</small><strong>{snapshot?.totalBreakdowns ?? 0} · {format(snapshot?.avgDurabilityPct ?? 100)}%</strong><span>Paradas: {formatHours(snapshot?.totalDowntime ?? 0)}-máquina · {usd(snapshot?.maintenanceCost ?? 0)}</span></div>
            </div>

            {snapshot && snapshot.lots.some((lot) => lot.status === "waiting_material") && (
              <div className="factory-material-warning" role="status"><strong>Hay lotes esperando material</strong><p>Los lotes disponibles seguirán procesándose; si los demás siguen esperando, la simulación se detendrá.</p></div>
            )}
          </section>

          <section className="factory-workspace">
            <div className="factory-stage-panel">
              <div className="factory-stage-header">
                <div><h2>Recorrido por la fábrica</h2><p>Arrastra para girar · rueda para acercar · selecciona una máquina</p></div>
                <div className="factory-stage-actions">
                  <button type="button" onClick={() => { setCameraPreset("iso"); setCameraTrigger((c) => c + 1); }}><RotateCcw size={15} />Isométrica</button>
                  <button type="button" onClick={() => { setCameraPreset("top"); setCameraTrigger((c) => c + 1); }}>Planta (2D)</button>
                  <button type="button" onClick={() => { setCameraPreset("focus"); setCameraTrigger((c) => c + 1); }} disabled={!machine}>Enfocar {machine || "máquina"}</button>
                </div>
              </div>
              <div className="factory-canvas">
                <SceneErrorBoundary key={sceneKey} onRetry={() => setSceneKey((key) => key + 1)}>
                  <FactoryScene
                    machines={sceneMachines}
                    selected={machine}
                    onSelect={setMachine}
                    config={config}
                    snapshot={snapshot}
                    transfers={transfers}
                    playing={playing}
                    layout={resources.simulation?.machines}
                    cameraPreset={cameraPreset}
                    cameraTrigger={cameraTrigger}
                  />
                </SceneErrorBoundary>
                <div className="factory-canvas-hud" aria-hidden="true">
                  <span><i style={{ background: "#10b981" }} />Libre</span>
                  <span><i style={{ background: "#f5a335" }} />Ocupada</span>
                  <span><i style={{ background: "#8b5cf6" }} />Cambio</span>
                  <span><i style={{ background: "#ef4444" }} />Parada</span>
                </div>
              </div>
              <div className="factory-legend">
                <span><i className="associated" />Máquina activa</span>
                <span><i className="unassociated" />Otra máquina</span>
                <span><i style={{ background: "#10b981" }} />Libre</span>
                <span><i style={{ background: "#f5a335" }} />Procesando</span>
                <span><i style={{ background: "#8b5cf6" }} />Cambio formato</span>
                <span><i style={{ background: "#ef4444" }} />Parada / Falla</span>
              </div>
              {snapshot && config && (
                <SimulationGantt
                  title="Línea de tiempo en vivo (Gantt por máquina)"
                  intervals={liveTimeline}
                  products={config.products.map((p) => p.code)}
                  machines={config.products.flatMap((p) => p.operations.map((o) => o.machine)).filter((v, i, a) => a.indexOf(v) === i)}
                  currentTime={snapshot.time}
                  horizon={validation?.horizon}
                  maxTime={Math.max(validation?.horizon ?? 1, snapshot.time)}
                />
              )}
            </div>

            <aside className="factory-detail">
              <p className="eyebrow">Detalle de máquina</p>
              {selectedMachine ? (
                <>
                  <h2>{selectedMachine.machine_code}</h2>
                  <div className="factory-utilization">
                    <span>Estado simulado</span>
                    <strong>{simMachine ? (simMachine.state === "breakdown" ? "Parada por falla" : simMachine.state === "changeover" ? "Cambio de formato" : simMachine.processing ? "Ocupada" : "Libre") : "Sin simular"}</strong>
                    <small>{simMachine?.processing ? `Procesando lote ${simMachine.processing.id} · ${simMachine.processing.product}` : simMachine ? "Esperando lotes" : "Fuera de la simulación"}</small>
                  </div>
                  <dl className="factory-detail-values">
                    <div><dt>Durabilidad restante</dt><dd>{format(simMachine?.durabilityPct ?? 100)} %</dd><div className="durability-meter"><span style={{ width: `${simMachine?.durabilityPct ?? 100}%` }} /></div></div>
                    <div><dt>Cambios / Fallas</dt><dd>{simMachine?.changeoverCount ?? 0} cambios · {simMachine?.breakdowns ?? 0} fallas</dd></div>
                    <div><dt>En cola</dt><dd>{simMachine?.queue.length ?? 0} lotes</dd></div>
                    {simMachine?.processing && snapshot && (
                      <div><dt>Avance del lote en esta máquina</dt><dd>{format(Math.min(100, Math.max(0, (snapshot.time - simMachine.processing.startedAt) / Math.max(1e-6, simMachine.processing.endsAt - simMachine.processing.startedAt) * 100)))} %</dd></div>
                    )}
                    <div><dt>Lotes procesados</dt><dd>{simMachine?.completed ?? 0}</dd></div>
                    <div><dt>Utilización del plan 05 · periodo {period}</dt><dd>{selectedPlan ? `${format(selectedPlan.utilization_pct)} %` : "Sin datos"}</dd></div>
                  </dl>
                  <p className="factory-detail-products">Productos en esta máquina: {config ? selectedProducts.join(", ") || "ninguno en este plan" : selectedMachine.products.map((item) => item.product_code).join(", ") || "Sin datos"}</p>
                </>
              ) : <p>Selecciona una máquina en la escena o en la lista.</p>}
            </aside>
          </section>

          {comparison && config && (() => {
            const isIntegral = comparisonKind === "integral" && Boolean(integralReport);
            const beforeM = isIntegral
              ? integralReport!.before
              : isolatedReport
                ? isolatedReport.baseline.metrics
                : null;
            const afterM = isIntegral
              ? integralReport!.after
              : isolatedReport
                ? isolatedReport.alternative.metrics
                : null;
            const deltaM = isIntegral ? integralReport!.delta : isolatedReport?.delta ?? null;
            const beforeTimeline = isIntegral
              ? integralReport!.beforeTimeline
              : isolatedReport
                ? isolatedReport.baseline.timeline
                : comparison.presentTimeline;
            const afterTimeline = isIntegral
              ? integralReport!.afterTimeline
              : isolatedReport
                ? isolatedReport.alternative.timeline
                : comparison.optimizedTimeline;
            const beforeKpis = isIntegral
              ? integralReport!.beforeKpis
              : isolatedReport
                ? isolatedReport.baseline.kpis
                : comparison.presentKpis;
            const afterKpis = isIntegral
              ? integralReport!.afterKpis
              : isolatedReport
                ? isolatedReport.alternative.kpis
                : comparison.optimizedKpis;
            const afterModeText = savedSchedule?.config
              ? `${policyModeLabel(savedSchedule.config.maintenanceProfile?.mode)} + cambio de ${formatHours(savedSchedule.config.changeoverTime ?? 0)}`
              : `Predictivo + cambio de ${formatHours(CHANGEOVER_TIME_IMPROVED)}`;
            const beforeTitle = isIntegral
              ? `Antes · Plan de referencia L4L/FIFO (${policyModeLabel(integralReport!.beforeConfig.maintenanceProfile?.mode)} + cambio de ${formatHours(integralReport!.beforeConfig.changeoverTime ?? 0)})`
              : `Base aislada (plan congelado) · Correctivo + cambio de ${formatHours(CHANGEOVER_TIME_PRESENT)}`;
            const afterTitle = isIntegral
              ? `Después · Corrida principal M05 (${afterModeText})`
              : `Alternativa aislada (plan congelado) · Predictivo + cambio de ${formatHours(CHANGEOVER_TIME_IMPROVED)}`;
            const beforeComm = principalMonthly?.beforeByPeriod[period];
            const afterComm = principalMonthly?.afterByPeriod[period];
            const maxGanttTime = Math.max(activeBeforeMakespan, activeAfterMakespan, comparison.horizonUsed);

            return (
              <section className="optimization-panel" style={{ marginTop: 14 }}>
                <div className="optimization-panel-heading">
                  <div>
                    <p className="eyebrow">
                      {isIntegral
                        ? "Comparación Integral de Planificación (cantidades x_ref independientes vs. x* principal)"
                        : "Comparación Aislada de Política Operativa (plan, orden, lotes y liberaciones congelados)"}
                    </p>
                    <h2>Antes vs. Después lado a lado (Gantt, métricas de horizonte y KPIs)</h2>
                  </div>
                  <span>Ventana operativa W: {formatHours(comparison.horizonUsed)}</span>
                </div>

                {isIntegral && beforeComm && afterComm && (
                  <div className="resource-table optimization-table" style={{ marginTop: 10 }}>
                    <table>
                      <thead>
                        <tr>
                          <th scope="col">Indicador comercial del Mes {period} (evaluador común M05B)</th>
                          <th scope="col">Antes · Referencia L4L/FIFO</th>
                          <th scope="col">Después · Corrida principal M05</th>
                          <th scope="col">Diferencia (Después − Antes)</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr><td><strong>Producción mensual planificada (m)</strong></td><td>{format(beforeComm.total_production)}</td><td>{format(afterComm.total_production)}</td><td>{signedFmt(afterComm.total_production - beforeComm.total_production)}</td></tr>
                        <tr><td><strong>Contrato atendido / Faltante (m)</strong></td><td>{format(beforeComm.contract_delivered)} / {format(beforeComm.contract_shortage)}</td><td>{format(afterComm.contract_delivered)} / 0</td><td>{signedFmt(-beforeComm.contract_shortage)} m faltante</td></tr>
                        <tr><td><strong>Ventas opcionales atendidas (m)</strong></td><td>{format(beforeComm.optional_sales)}</td><td>{format(afterComm.optional_sales)}</td><td>{signedFmt(afterComm.optional_sales - beforeComm.optional_sales)}</td></tr>
                        <tr><td><strong>Inventario final del mes (m)</strong></td><td>{format(beforeComm.ending_inventory)}</td><td>{format(afterComm.ending_inventory)}</td><td>{signedFmt(afterComm.ending_inventory - beforeComm.ending_inventory)}</td></tr>
                        <tr><td><strong>Margen económico del periodo (USD)</strong></td><td>{usd(beforeComm.period_margin)}</td><td>{usd(afterComm.period_margin)}</td><td>{signedUsdFmt(afterComm.period_margin - beforeComm.period_margin)}</td></tr>
                      </tbody>
                    </table>
                  </div>
                )}

                <div className="sim-compare-grid" style={{ marginTop: 14 }}>
                  <SimulationGantt
                    title={beforeTitle}
                    intervals={beforeTimeline}
                    products={(isIntegral ? integralReport!.beforeConfig : config).products.map((p) => p.code)}
                    horizon={comparison.horizonUsed}
                    maxTime={maxGanttTime}
                  />
                  <SimulationGantt
                    title={afterTitle}
                    intervals={afterTimeline}
                    products={(isIntegral ? integralReport!.afterConfig : config).products.map((p) => p.code)}
                    horizon={comparison.horizonUsed}
                    maxTime={maxGanttTime}
                  />
                </div>

                {beforeM && afterM && deltaM && (
                  <div className="resource-table optimization-table" style={{ marginTop: 14 }}>
                    <table>
                      <thead>
                        <tr>
                          <th scope="col">Indicador operativo DES (Mes {period})</th>
                          <th scope="col">{isIntegral ? "Antes (Referencia L4L/FIFO)" : "Base (Correctivo + 4 h)"}</th>
                          <th scope="col">{isIntegral ? "Después (Corrida principal)" : "Alternativa (Predictivo + SMED 2 h)"}</th>
                          <th scope="col">Diferencia con signo (Después − Antes)</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr><td><strong>Finalización dentro de ventana W ({formatHours(comparison.horizonUsed)})</strong></td><td>{beforeM.completedWithinHorizon ? "Completa en W" : `Incompleta (${format(beforeM.finishedWithinHorizon)} / ${format(beforeM.expectedQuantity)} m)`}</td><td>{afterM.completedWithinHorizon ? "Completa en W" : `Incompleta (${format(afterM.finishedWithinHorizon)} / ${format(afterM.expectedQuantity)} m)`}</td><td>{signedFmt(deltaM.finishedWithinHorizon)} m en W</td></tr>
                        <tr><td><strong>Makespan eventual (duración total)</strong></td><td>{formatHours(beforeM.makespan)}</td><td>{formatHours(afterM.makespan)}</td><td>{deltaM.makespan >= 0 ? "+" : "-"}{formatHours(Math.abs(deltaM.makespan))}</td></tr>
                        <tr><td><strong>Exceso sobre ventana W</strong></td><td>{formatHours(beforeM.overrunSeconds)}</td><td>{formatHours(afterM.overrunSeconds)}</td><td>{deltaM.overrunSeconds >= 0 ? "+" : "-"}{formatHours(Math.abs(deltaM.overrunSeconds))}</td></tr>
                        <tr><td><strong>Fallas y tiempo detenido acumulado</strong></td><td>{beforeM.breakdowns} ({formatHours(beforeM.downtime)}-máq)</td><td>{afterM.breakdowns} ({formatHours(afterM.downtime)}-máq)</td><td>{signedFmt(deltaM.breakdowns)} fallas</td></tr>
                        <tr><td><strong>Cambios de formato y tiempo acumulado</strong></td><td>{beforeM.changeovers} ({formatHours(beforeM.changeoverTime)}-máq)</td><td>{afterM.changeovers} ({formatHours(afterM.changeoverTime)}-máq)</td><td>{signedFmt(deltaM.changeovers)} cambios</td></tr>
                        <tr><td><strong>Durabilidad media restante</strong></td><td>{format(beforeM.avgDurabilityPct)} %</td><td>{format(afterM.avgDurabilityPct)} %</td><td>{signedFmt(deltaM.avgDurabilityPct)} pts</td></tr>
                        <tr><td><strong>Subtotal operativo 3D (setup + reparaciones)</strong></td><td>{usd(beforeM.operationalSubtotal)}</td><td>{usd(afterM.operationalSubtotal)}</td><td>{signedUsdFmt(deltaM.operationalSubtotal)}</td></tr>
                      </tbody>
                    </table>
                  </div>
                )}

                <div className="resource-table optimization-table" style={{ marginTop: 14 }}>
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">Máquina</th>
                        <th scope="col">Utilización Antes</th>
                        <th scope="col">Disponibilidad Antes</th>
                        <th scope="col">Utilización Después</th>
                        <th scope="col">Disponibilidad Después</th>
                      </tr>
                    </thead>
                    <tbody>
                      {afterKpis.perMachine.map((optRow) => {
                        const preRow = beforeKpis.perMachine.find((m) => m.machine === optRow.machine);
                        return (
                          <tr key={optRow.machine}>
                            <td><strong>{optRow.machine}</strong></td>
                            <td>{preRow ? `${format(preRow.utilization * 100)} %` : "—"}</td>
                            <td>{preRow ? `${format(preRow.availability * 100)} %` : "—"}</td>
                            <td>{format(optRow.utilization * 100)} %</td>
                            <td>{format(optRow.availability * 100)} %</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {liveKpis && (
                  <p className="factory-hint">
                    Tras {formatHours(snapshot?.time ?? 0)} de simulación, se completan {format(liveKpis.throughput * secondsPerHour)} m/h en promedio. Tiempo medio por lote {formatHours(liveKpis.avgLeadTime)} · Cuello de botella {liveKpis.bottleneck ? `${liveKpis.bottleneck.machine} (${format(liveKpis.bottleneck.utilization * 100)}%)` : "—"}.
                  </p>
                )}
              </section>
            );
          })()}

          <section className="optimization-panel" style={{ marginTop: 14 }}>
            <div className="optimization-panel-heading">
              <div><p className="eyebrow">Transparencia metodológica</p><h2>Alcance y limitaciones del Simulador 3D</h2></div>
              <span>DES determinista mensual</span>
            </div>
            <ul style={{ margin: "8px 0 0 18px", fontSize: 13, lineHeight: 1.55 }}>
              <li>Cada periodo mensual se simula de forma independiente: el estado de colas, la durabilidad de máquinas y el tiempo de cambio se reinician al inicio de cada mes (no existe WIP continuo entre meses).</li>
              <li>Cuando el archivo Excel no incluye la hoja explícita <code>Sim_Rutas</code>, el sistema propone asignaciones de etapa-máquina de forma determinista con fines de visualización.</li>
              <li>El simulador de eventos discretos evalúa y reproduce secuencias factibles; no reoptimiza el modelo MILP ni sustituye el margen integral del Módulo 05 (el subtotal operativo 3D incluye únicamente setup y reparaciones del mes).</li>
            </ul>
          </section>

          <section className="optimization-panel factory-machine-list">
            <div><h2>Máquinas de la fábrica</h2><p>Selecciona una máquina para ver su estado, durabilidad, cambios y fallas en esta simulación.</p></div>
            <div className="factory-machine-buttons">
              {sceneMachines.map((item) => {
                const current = snapshot?.machines[item.code];
                return (
                  <button type="button" key={item.code} onClick={() => setMachine(item.code)} aria-pressed={machine === item.code} className={`${machine === item.code ? "selected " : ""}${item.associated ? "associated" : ""}`}>
                    <strong>{item.code}</strong>
                    <span>{current ? `${current.state === "breakdown" ? "Parada" : current.state === "changeover" ? "Cambio" : current.processing ? "Ocupada" : "Libre"} · ${current.queue.length} cola · ${format(current.durabilityPct)}%` : "Fuera de simulación"}</span>
                  </button>
                );
              })}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
