"use client";

import { useEffect, useState } from "react";
import { PlayCircle } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import type { ProductionResourcesOverview } from "../lib/production-resources-types";
import type { OptimizationRunDetail, ProductionOptimizationOverview } from "../lib/production-optimization-types";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export function FactoryVisualizationModule() {
  const [resources, setResources] = useState<ProductionResourcesOverview | null>(null);
  const [overview, setOverview] = useState<ProductionOptimizationOverview | null>(null);
  const [runId, setRunId] = useState("");
  const [run, setRun] = useState<OptimizationRunDetail | null>(null);
  const [product, setProduct] = useState("");
  const [period, setPeriod] = useState(0);
  const [machine, setMachine] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    async function load() {
      const [resourceResponse, runResponse] = await Promise.all([
        authenticatedFetch(`${api}/production-resources/overview`, { cache: "no-store" }),
        authenticatedFetch(`${api}/production-optimization/overview`, { cache: "no-store" }),
      ]);
      if (!resourceResponse.ok || !runResponse.ok) throw new Error("No se pudieron cargar el catálogo y las ejecuciones del dataset activo.");
      const data = await resourceResponse.json() as ProductionResourcesOverview;
      const runs = await runResponse.json() as ProductionOptimizationOverview;
      if (!alive) return;
      setResources(data); setOverview(runs);
      setProduct(data.products[0]?.product_code ?? ""); setPeriod(data.periods[0] ?? 0);
      setRunId(runs.recent_runs.find((item) => item.status === "succeeded")?.id ?? "");
    }
    load().catch((e) => { if (alive) setError(e instanceof Error ? e.message : "No se pudo cargar la vista."); });
    return () => { alive = false; };
  }, []);
  useEffect(() => {
    let alive = true;
    setRun(null);
    if (runId) authenticatedFetch(`${api}/production-optimization/runs/${runId}`, { cache: "no-store" })
      .then(async (response) => { if (!response.ok) throw new Error("No se pudo consultar la corrida."); return response.json() as Promise<OptimizationRunDetail>; })
      .then((data) => { if (alive) setRun(data); })
      .catch((e) => { if (alive) setError(e.message); });
    return () => { alive = false; };
  }, [runId]);
  const selectedProduct = resources?.products.find((item) => item.product_code === product);
  const selectedPlan = run?.dataset_id === resources?.dataset.id ? run?.machine_plans.find((item) => item.machine_code === machine && item.period === period) : undefined;
  return <div className="module-view">
    <section className="module-hero"><div className="module-hero-copy"><p className="eyebrow">Módulo 09</p><div className="module-title-row"><span><PlayCircle size={23} /></span><h1>Vista ilustrativa de la fábrica</h1></div><p>Explora productos, etapas y uso agregado de máquinas.</p></div></section>
    <section className="data-caveat"><div><strong>Representación didáctica</strong><p>La distribución en perspectiva es ilustrativa: no representa posiciones físicas, recorridos entre máquinas, colas ni tiempos de inicio y fin. El modelo no dispone de esos datos.</p></div></section>
    {run && run.input_snapshot.capacity_policy !== "first_period_constant_per_machine" && <section className="data-caveat"><div><strong>Corrida anterior</strong><p>La utilización procede de una ejecución que no registra la política actual de capacidad constante.</p></div></section>}
    {error && <section className="resource-state error" role="alert">{error}</section>}
    {resources && <><section className="optimization-panel"><h2>Selecciona el contexto</h2><div className="factory-controls"><label>Producto <select value={product} onChange={(e) => setProduct(e.target.value)}>{resources.products.map((item) => <option key={item.product_code} value={item.product_code}>{item.product_code}</option>)}</select></label><label>Periodo <select value={period} onChange={(e) => setPeriod(Number(e.target.value))}>{resources.periods.map((item) => <option key={item} value={item}>{item}</option>)}</select></label><label>Ejecución <select value={runId} onChange={(e) => setRunId(e.target.value)}><option value="">Sin corrida</option>{overview?.recent_runs.filter((item) => item.status === "succeeded").map((item) => <option key={item.id} value={item.id}>Escenario {item.scenario} · {item.id.slice(0, 8)} · {new Date(item.created_at).toLocaleString("es-PE")}</option>)}</select></label></div><p>Etapas del producto {product}: {selectedProduct?.route.map((item) => `${item.stage}`).join(" → ") || "sin datos"}. Las asociaciones producto-máquina se muestran aparte; la fuente no vincula aquí cada máquina a una etapa específica.</p></section>
      <section className="optimization-panel"><h2>Máquinas asociadas al producto</h2><p>Selecciona una máquina para ver su utilización en el período. El color distingue máquinas asociadas al producto en el catálogo activo; la barra muestra utilización agregada de la corrida, no una secuencia de operaciones.</p><div className="factory-scene">{resources.machines.map((item) => {
        const compatible = selectedProduct?.machines.some((entry) => entry.machine_code === item.machine_code);
        const plan = run?.dataset_id === resources.dataset.id ? run.machine_plans.find((entry) => entry.machine_code === item.machine_code && entry.period === period) : undefined;
        return <button type="button" key={item.machine_code} onClick={() => setMachine(item.machine_code)} aria-pressed={machine === item.machine_code} className={`factory-machine ${compatible ? "compatible" : ""} ${machine === item.machine_code ? "selected" : ""}`}><strong>{item.machine_code}</strong><span>{plan ? `${Number(plan.utilization_pct).toLocaleString("es-PE", { maximumFractionDigits: 2 })} % uso` : "Sin corrida"}</span>{plan && <meter min={0} max={100} value={Math.max(0, Math.min(100, Number(plan.utilization_pct)))} aria-label={`Utilización de máquina ${item.machine_code}`} />}</button>;
      })}</div>{machine && <p>Máquina {machine}: {selectedPlan ? `${Number(selectedPlan.regular_used).toLocaleString("es-PE")} de ${Number(selectedPlan.regular_capacity).toLocaleString("es-PE")} capacidad regular y ${Number(selectedPlan.overtime_used).toLocaleString("es-PE")} de ${Number(selectedPlan.overtime_capacity).toLocaleString("es-PE")} capacidad extraordinaria.` : "selecciona una corrida completada para ver el uso."}</p>}</section></>}
  </div>;
}
