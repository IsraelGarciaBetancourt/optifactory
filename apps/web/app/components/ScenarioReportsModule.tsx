"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, BarChart3 } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import { useAuth } from "../lib/auth-context";
import type { OptimizationRunDetail, ProductionOptimizationOverview } from "../lib/production-optimization-types";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
const labels = {
  regular_capacity_factor: "Capacidad regular",
  overtime_capacity_factor: "Capacidad extraordinaria",
  price_factor: "Precios de venta",
  product_cost_factor: "Costo de producto",
  machine_cost_factor: "Costo de máquina",
  holding_cost_factor: "Costo de inventario",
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
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadOverview = useCallback(async () => {
    const response = await authenticatedFetch(`${api}/production-optimization/overview`, { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail ?? "No se pudieron consultar las ejecuciones.");
    const data = payload as ProductionOptimizationOverview;
    setOverview(data);
    setSelected((current) => current || data.recent_runs.find((run) => run.status === "succeeded" && (mode === "reports" || run.result_summary.plan_type !== "contract_only"))?.id || "");
  }, [mode]);
  useEffect(() => { loadOverview().catch((e) => setError(e.message)); }, [loadOverview]);
  useEffect(() => {
    let cancelled = false;
    setSource(null);
    setExperiment(null);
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
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(Object.fromEntries(values)),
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
  return <div className="module-view">
    <section className="module-hero"><div className="module-hero-copy"><p className="eyebrow">{mode === "scenarios" ? "Módulo 08" : "Módulo 10"}</p><div className="module-title-row"><span>{mode === "scenarios" ? <Activity size={23} /> : <BarChart3 size={23} />}</span><h1>{mode === "scenarios" ? "Simulador de escenarios" : "Resultados y reportes"}</h1></div><p>{mode === "scenarios" ? "Evalúa cambios controlados sobre una ejecución guardada." : "Consulta y exporta los datos de una ejecución guardada."}</p></div></section>
    {mode === "scenarios" && !canEdit && <section className="data-caveat"><div><strong>Acceso de consulta</strong><p>Solo un administrador puede iniciar simulaciones.</p></div></section>}
    {error && <section className="resource-state error" role="alert">{error}</section>}
    <section className="optimization-panel"><h2>Selecciona una ejecución</h2><p>Se muestran las últimas diez ejecuciones del dataset activo. Para probar otro escenario de demanda, primero ejecútalo en Optimización.</p><label>Corrida <select value={selected} onChange={(e) => setSelected(e.target.value)}><option value="">Seleccionar</option>{runs.map((run) => <option key={run.id} value={run.id}>{run.result_summary.plan_type === "experiment" ? "Simulación · " : run.result_summary.plan_type === "contract_only" ? "Solo contratos · " : "Optimización · "}Escenario {run.scenario} · {new Date(run.created_at).toLocaleString("es-PE")} · {run.id.slice(0, 8)}</option>)}</select></label>
      {source && source.input_snapshot.capacity_policy !== "first_period_constant_per_machine" && <p>Esta corrida anterior no registra la política actual de capacidad constante. Ejecuta de nuevo el optimizador antes de crear una simulación comparable.</p>}
      {source && <p>Corrida {source.id} · escenario {source.scenario} · {source.contract_code} · margen {usd(source.result_summary.modeled_margin)} · HiGHS {source.solver_version}</p>}
    </section>
    {mode === "scenarios" && source && <section className="optimization-panel"><h2>Parámetros del experimento</h2><p>100 % conserva el valor de la corrida seleccionada. Los factores se aplican uniformemente a todos los productos, máquinas y períodos; los precios incluyen ventas contractuales y opcionales. Los cambios son simulados y no modifican el dataset.</p><div className="scenario-inputs">{(Object.entries(labels) as [FactorKey, string][]).map(([key, label]) => <label key={key}>{label} (%)<input type="number" min="0" max="300" step="1" value={factors[key]} onChange={(e) => setFactors({ ...factors, [key]: e.target.value })} /></label>)}</div><button type="button" className="optimization-run-button" disabled={!canEdit || busy || Boolean(experiment && ["queued", "running"].includes(experiment.status))} onClick={simulate}>Ejecutar simulación</button></section>}
    {mode === "scenarios" && source && experiment && experiment.input_snapshot.experiment_source_run_id === source.id && <section className="optimization-panel"><h2>Resultado del experimento</h2><p>Corrida simulada: {experiment.id} · estado: {experiment.status}</p>{experiment.status === "failed" && <p role="alert">{experiment.error_message ?? "El solver no encontró una solución."}</p>}{experiment.status === "succeeded" && <><div className="resource-table optimization-table"><table><thead><tr><th>Indicador</th><th>Corrida original</th><th>Simulación</th></tr></thead><tbody>{[["Margen modelado", "modeled_margin"], ["Producción", "total_production"], ["Ventas opcionales", "non_contract_sales_accepted"], ["Utilización máxima (%)", "max_machine_utilization_pct"]].map(([label, key]) => <tr key={key}><td>{label}</td><td>{key === "modeled_margin" ? usd(source.result_summary[key]) : format(source.result_summary[key])}</td><td>{key === "modeled_margin" ? usd(experiment.result_summary[key]) : format(experiment.result_summary[key])}</td></tr>)}</tbody></table></div><p>La diferencia refleja condiciones distintas; no representa una mejora histórica. Residuo máximo: {experiment.result_summary.max_constraint_violation}.</p><button type="button" className="optimization-run-button" onClick={() => download(experiment.id)}>Descargar simulación en Excel</button></>}</section>}
    {mode === "reports" && source && <section className="optimization-panel"><h2>Reportes Excel y PDF</h2><p>Incluye resultados por producto, máquina y mercado, además de los supuestos almacenados. Excel incluye también los coeficientes guardados. Las ejecuciones antiguas pueden no tener una instantánea completa.</p><button type="button" className="optimization-run-button" onClick={() => download(source.id)}>Descargar Excel</button><button type="button" className="optimization-run-button" onClick={() => download(source.id, "pdf")}>Descargar PDF</button></section>}
  </div>;
}
