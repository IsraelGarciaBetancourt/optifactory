"use client";
import { ModuleRecovery } from "./ModuleRecovery";

import { useCallback, useEffect, useState } from "react";
import { Activity, BarChart3, Sparkles } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import { useAuth } from "../lib/auth-context";
import { ScenarioAssistant } from "./ScenarioAssistant";
import type { OptimizationRunDetail, ProductionOptimizationOverview } from "../lib/production-optimization-types";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
const labels = {
  regular_capacity_factor: "Capacidad regular",
  overtime_capacity_factor: "Capacidad extraordinaria",
  price_factor: "Precios de venta",
  product_cost_factor: "Costo de producto",
  machine_cost_factor: "Costo de máquina",
  holding_cost_factor: "Costo de inventario",
  contract_demand_factor: "Demanda contractual",
  non_contract_demand_factor: "Demanda opcional",
} as const;
type FactorKey = keyof typeof labels;
const initialFactors = Object.fromEntries(Object.keys(labels).map((key) => [key, "100"])) as Record<FactorKey, string>;
const format = (value: string | number | null | undefined) => Number(value ?? 0).toLocaleString("es-PE", { maximumFractionDigits: 2 });
const usd = (value: string | number | null | undefined) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(Number(value ?? 0));

export function ScenarioReportsModule({ mode }: { mode: "scenarios" | "reports" }) {
  const canEdit = useAuth().user?.role === "admin";
  const [overview, setOverview] = useState<ProductionOptimizationOverview | null>(null);
  const [selected, setSelected] = useState("");
  const [source, setSource] = useState<OptimizationRunDetail | null>(null);
  const [experiment, setExperiment] = useState<OptimizationRunDetail | null>(null);
  const [factors, setFactors] = useState(initialFactors);
  const [scopeMachine, setScopeMachine] = useState("");
  const [scopePeriod, setScopePeriod] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadOverview = useCallback(async () => {
    const response = await authenticatedFetch(`${api}/production-optimization/overview`, { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail ?? "No se pudieron consultar las ejecuciones.");
    const data = payload as ProductionOptimizationOverview;
    setOverview(data);
    setSelected((current) => current || (data.recent_runs.find((run) => run.status === "succeeded" && (mode === "reports" || !["contract_only", "experiment"].includes(String(run.result_summary.plan_type)))) ?? data.recent_runs.find((run) => run.status === "succeeded" && (mode === "reports" || run.result_summary.plan_type !== "contract_only")))?.id || "");
  }, [mode]);
  useEffect(() => { loadOverview().catch((e) => setError(e.message)); }, [loadOverview]);
  useEffect(() => {
    let cancelled = false;
    setSource(null);
    setExperiment(null);
    setScopeMachine("");
    setScopePeriod("");
    setError("");
    if (selected) authenticatedFetch(`${api}/production-optimization/runs/${selected}`, { cache: "no-store" })
      .then(async (response) => { if (!response.ok) throw new Error("No se pudo consultar la ejecución."); return response.json() as Promise<OptimizationRunDetail>; })
      .then((data) => { if (!cancelled) setSource(data); })
      .catch((e) => { if (!cancelled) setError(e.message); });
    return () => { cancelled = true; };
  }, [selected]);
  useEffect(() => {
    if (!experiment || !["queued", "running"].includes(experiment.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const response = await authenticatedFetch(`${api}/production-optimization/runs/${experiment.id}`, { cache: "no-store" });
        if (!response.ok) throw new Error("No se pudo consultar la simulación.");
        const data = await response.json() as OptimizationRunDetail;
        setExperiment((current) => current?.id === data.id ? data : current);
      } catch (e) { setError(e instanceof Error ? e.message : "No se pudo consultar la simulación."); }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [experiment?.id, experiment?.status]);

  async function simulate() {
    if (!source) return;
    const values = Object.entries(factors).map(([key, value]) => [key, Number(value) / 100] as const);
    if (Object.values(factors).some((value) => value.trim() === "") || values.some(([, value]) => !Number.isFinite(value) || value < 0 || value > 3)) {
      setError("Cada porcentaje debe estar entre 0 y 300."); return;
    }
    setBusy(true); setError(""); setExperiment(null);
    try {
      const response = await authenticatedFetch(`${api}/production-optimization/runs/${source.id}/experiments`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
          ...Object.fromEntries(values), capacity_machine_code: scopeMachine || null, capacity_period: scopePeriod ? Number(scopePeriod) : null,
        }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo iniciar la simulación.");
      setExperiment(payload as OptimizationRunDetail);
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo iniciar la simulación."); }
    finally { setBusy(false); }
  }

  async function download(id: string, kind: "xlsx" | "pdf" = "xlsx") {
    setError("");
    try {
      const response = await authenticatedFetch(`${api}/production-optimization/runs/${id}/report.${kind}`);
      if (!response.ok) { const payload = await response.json(); throw new Error(payload.detail ?? "No se pudo exportar el reporte."); }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a"); link.href = url; link.download = `optifactory-${id}.${kind}`; link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo exportar el reporte."); }
  }

  const runs = overview?.recent_runs.filter((run) => run.status === "succeeded" && (mode === "reports" || run.result_summary.plan_type !== "contract_only")) ?? [];
  return <div className={`module-view ${mode === "scenarios" ? "assistant-module" : ""}`}>
    <section className="module-hero"><div className="module-hero-copy"><p className="eyebrow">{mode === "scenarios" ? "Módulo 08" : "Módulo 10"}</p><div className="module-title-row"><span>{mode === "scenarios" ? <Sparkles size={23} /> : <BarChart3 size={23} />}</span><h1>{mode === "scenarios" ? "Asistente" : "Resultados y reportes"}</h1></div><p>{mode === "scenarios" ? "Entiende tu plan de producción y explora qué pasaría si cambian sus condiciones." : "Consulta y exporta los datos de una ejecución guardada."}</p></div></section>
    {mode === "scenarios" && !canEdit && <section className="data-caveat"><div><strong>Acceso de consulta</strong><p>Solo un administrador puede iniciar simulaciones o consultas al asistente.</p></div></section>}
    {error && <section className="resource-state error" role="alert">{error}</section>}
    {error && <ModuleRecovery needsPlan={true} />}
    <section className="optimization-panel assistant-source"><div className="assistant-source-intro"><p className="eyebrow">Elige la fuente de tu consulta</p><h2>¿Qué plan quieres consultar?</h2><p>El asistente usa el dataset activo y el resultado de optimización que selecciones.</p></div><label>Plan guardado<select value={selected} onChange={(e) => setSelected(e.target.value)}><option value="">{mode === "scenarios" ? "Solo dataset activo" : "Seleccionar"}</option>{runs.map((run) => <option key={run.id} value={run.id}>{run.result_summary.plan_type === "experiment" ? "Simulación · " : run.result_summary.plan_type === "contract_only" ? "Solo contratos · " : "Optimización · "}Escenario {run.scenario} · {new Date(run.created_at).toLocaleString("es-PE")} · {run.id.slice(0, 8)}</option>)}</select></label>
      {source && source.input_snapshot.capacity_policy !== "first_period_constant_per_machine" && <p>Esta corrida anterior no registra la política actual de capacidad constante. Ejecuta de nuevo el optimizador antes de crear una simulación comparable.</p>}
      {overview && <div className="assistant-source-summary"><span>Archivo activo <strong>{overview.dataset.original_filename}</strong></span><span>Versión <strong>{overview.dataset.version}</strong></span></div>}
      {source && <div className="assistant-source-summary"><span>Escenario <strong>{source.scenario}</strong></span><span>Contrato <strong>{source.contract_code}</strong></span><span>Margen modelado <strong>{usd(source.result_summary.modeled_margin)}</strong></span><span>Penalización opcional <strong>{usd(source.result_summary.stockout_penalty_cost)}</strong></span><span>Objetivo penalizado <strong>{usd(source.objective_value)}</strong></span></div>}
      {mode === "scenarios" && overview && runs.length === 0 && <p className="assistant-empty">Aún no hay planes completados. Puedes consultar el dataset o calcular un plan en Optimización de producción.</p>}
    </section>
    {mode === "scenarios" && overview && <ScenarioAssistant key={`${overview.dataset.id}-${selected}`} datasetId={overview.dataset.id} runId={source?.id} canAsk={canEdit && (!selected || !!source)} />}
    {mode === "scenarios" && source && <details className="assistant-experiment"><summary><span><strong>¿Qué pasaría si cambian las condiciones?</strong><small>Simula cambios de capacidad, precios o costos</small></span></summary><p>100 % conserva el valor de origen. Aplica un cambio por vez para medir su efecto. Los filtros de máquina y periodo se aplican solo a la capacidad.</p><div className="scenario-inputs">
      <label>Máquina para cambios de capacidad<select value={scopeMachine} onChange={(e) => setScopeMachine(e.target.value)}><option value="">Todas las máquinas</option>{[...new Set(source.machine_plans.map((row) => row.machine_code))].map((code) => <option key={code}>{code}</option>)}</select></label>
      <label>Periodo para cambios de capacidad<select value={scopePeriod} onChange={(e) => setScopePeriod(e.target.value)}><option value="">Todos los periodos</option>{[...new Set(source.machine_plans.map((row) => row.period))].map((period) => <option value={period} key={period}>Mes {period}</option>)}</select></label>{(Object.entries(labels) as [FactorKey, string][]).map(([key, label]) => <label key={key}>{label} (%)<input type="number" min="0" max="300" step="1" value={factors[key]} onChange={(e) => setFactors({ ...factors, [key]: e.target.value })} /></label>)}</div><button type="button" className="optimization-run-button" disabled={!canEdit || busy || Boolean(experiment && ["queued", "running"].includes(experiment.status))} onClick={simulate}>Calcular plan con estos cambios</button></details>}
    {mode === "scenarios" && source && experiment && experiment.input_snapshot.experiment_source_run_id === source.id && <section className="optimization-panel"><h2>Comparación de resultados</h2><p>{["queued", "running"].includes(experiment.status) ? "Calculando el nuevo escenario…" : experiment.status === "succeeded" ? "Compara el plan original con las nuevas condiciones." : "No se pudo completar la simulación."}</p>{experiment.status === "failed" && <p role="alert">{experiment.error_message ?? "El solver no encontró una solución."}</p>}{experiment.status === "succeeded" && <><div className="resource-table optimization-table"><table><thead><tr><th scope="col">Indicador</th><th scope="col">Plan original</th><th scope="col">Simulación</th></tr></thead><tbody>{[["Margen modelado", "modeled_margin"], ["Penalización opcional", "stockout_penalty_cost"], ["Objetivo penalizado", "objective_value"], ["Producción", "total_production"], ["Ventas opcionales", "non_contract_sales_accepted"], ["Utilización máxima (%)", "max_machine_utilization_pct"]].map(([label, key]) => <tr key={key}><td>{label}</td><td>{key === "objective_value" ? usd(source.objective_value) : ["modeled_margin", "stockout_penalty_cost"].includes(key) ? usd(source.result_summary[key]) : format(source.result_summary[key])}</td><td>{key === "objective_value" ? usd(experiment.objective_value) : ["modeled_margin", "stockout_penalty_cost"].includes(key) ? usd(experiment.result_summary[key]) : format(experiment.result_summary[key])}</td></tr>)}</tbody></table></div><p>La diferencia refleja condiciones distintas; no representa una mejora histórica. Residuo máximo: {experiment.result_summary.max_constraint_violation}.</p><button type="button" className="optimization-run-button" onClick={() => download(experiment.id)}>Descargar comparación en Excel</button></>}</section>}
    {mode === "reports" && source && (
      <>
        <section className="optimization-panel">
          <h2>Conclusiones, supuestos y limitaciones de la corrida</h2>
          <p>
            <strong>Corrida:</strong> <code>{source.id}</code> · <strong>Modo:</strong>{" "}
            {String(source.result_summary.optimization_mode ?? "legacy")} · <strong>Estado solver:</strong>{" "}
            <code>{source.solver_status ?? "—"}</code>
            {source.result_summary.engine_fingerprint && <> · <strong>Huella:</strong> <code>{String(source.result_summary.engine_fingerprint).slice(0, 20)}…</code></>}
          </p>
          <ul style={{ margin: "8px 0 0 18px", lineHeight: 1.55, fontSize: 13.5 }}>
            <li><strong>Decisión y cumplimiento:</strong> se planificaron {format(source.result_summary.total_production)} m cubriendo el 100 % de la demanda contractual del escenario {source.scenario} ({source.contract_code}) y atendiendo {format(source.result_summary.non_contract_sales_accepted)} m opcionales ({format(source.result_summary.non_contract_service_rate_pct)} % de servicio).</li>
            <li><strong>Puente económico:</strong> objetivo agregado MILP Z_A = {usd(source.result_summary.aggregate_objective_za ?? source.objective_value)} · margen efectivo validado M_seq = {usd(source.result_summary.effective_margin_mseq ?? source.result_summary.modeled_margin)} · resultado efectivo penalizado Z_ef = {usd(source.objective_value)}.</li>
            <li><strong>Supuestos y límites:</strong> las cifras representan resultados modelados bajo los parámetros del archivo activo ({overview?.dataset.original_filename ?? "dataset"}) y supuestos académicos declarados (ventana mensual de 210 h, costo unitario agregado c_p, política de mantenimiento configurada); no constituyen utilidades históricas auditadas.</li>
          </ul>
        </section>
        <section className="optimization-panel">
          <h2>Reportes Excel y PDF</h2>
          <p>Usa Excel para analizar las cifras (incluyendo puente económico y validación 3D) y PDF para compartir el resumen ejecutivo. Ambos reflejan exactamente los valores persistidos de la corrida.</p>
          <button type="button" className="optimization-run-button" onClick={() => download(source.id)}>Descargar Excel</button>{" "}
          <button type="button" className="optimization-run-button" onClick={() => download(source.id, "pdf")}>Descargar PDF</button>
        </section>
      </>
    )}
  </div>;
}
