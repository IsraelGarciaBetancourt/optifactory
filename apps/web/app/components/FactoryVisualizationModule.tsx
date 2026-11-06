"use client";

import dynamic from "next/dynamic";
import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Box, Pause, Play, RotateCcw, Square } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import { FactorySimulation, type SimulationConfig, type SimulationSnapshot } from "../lib/factory-simulation";
import { timeLabels, type ProjectUnits } from "../lib/project-units";
import type { ProductionResourcesOverview } from "../lib/production-resources-types";
import type { OptimizationRunDetail, ProductionOptimizationOverview } from "../lib/production-optimization-types";
import type { SceneMachine } from "./factory-3d/FactoryScene";
import { SimulationSetup } from "./factory-3d/SimulationSetup";

const FactoryScene = dynamic(() => import("./factory-3d/FactoryScene"), { ssr: false, loading: () => <div className="factory-3d-loading">Preparando la fábrica 3D…</div> });
const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
const format = (value: number | string) => Number(value).toLocaleString("es-PE", { maximumFractionDigits: 2 });

class SceneErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? <div className="factory-3d-fallback">No se pudo cargar la escena 3D. Puedes consultar las máquinas en la lista.</div> : this.props.children; }
}

export function FactoryVisualizationModule() {
  const [resources, setResources] = useState<ProductionResourcesOverview | null>(null);
  const [overview, setOverview] = useState<ProductionOptimizationOverview | null>(null);
  const [runId, setRunId] = useState("");
  const [run, setRun] = useState<OptimizationRunDetail | null>(null);
  const [product, setProduct] = useState("");
  const [period, setPeriod] = useState(0);
  const [machine, setMachine] = useState("");
  const [error, setError] = useState("");
  const [runError, setRunError] = useState("");
  const [overviewError, setOverviewError] = useState("");
  const [sceneKey, setSceneKey] = useState(0);
  const engine = useRef<FactorySimulation | null>(null);
  const [config, setConfig] = useState<SimulationConfig | null>(null);
  const [snapshot, setSnapshot] = useState<SimulationSnapshot | null>(null);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);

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
      if (data.simulation) setSpeed(Number(data.simulation.speed));
      setProduct(data.products[0]?.product_code ?? ""); setPeriod(data.periods[0] ?? 0);
      setRunId(runs?.recent_runs.find((item) => item.status === "succeeded" && item.dataset_id === data.dataset.id)?.id ?? "");
      setMachine(data.machines[0]?.machine_code ?? "");
    }
    load().catch((e) => { if (alive) setError(e instanceof Error ? e.message : "No se pudo cargar la fábrica."); });
    return () => { alive = false; };
  }, []);
  useEffect(() => {
    let alive = true;
    setRun(null); setRunError("");
    if (runId) {
      authenticatedFetch(`${api}/production-optimization/runs/${runId}`, { cache: "no-store" })
      .then(async (response) => { if (!response.ok) throw new Error("No se pudo consultar la ejecución seleccionada."); return response.json() as Promise<OptimizationRunDetail>; })
      .then((data) => { if (alive) setRun(data); })
      .catch((e: unknown) => { if (alive) setRunError(e instanceof Error ? e.message : "No se pudo consultar la ejecución."); });
    }
    return () => { alive = false; };
  }, [runId]);
  useEffect(() => {
    if (!playing) return;
    let previous = performance.now();
    const timer = window.setInterval(() => {
      const now = performance.now();
      const delta = Math.max(0, (now - previous) / 1000) * speed;
      previous = now;
      if (!engine.current) return;
      const next = engine.current.advance(delta);
      setSnapshot(next);
      if (next.complete || next.blocked) setPlaying(false);
    }, 100);
    return () => window.clearInterval(timer);
  }, [playing, speed]);

  function startSimulation(next: SimulationConfig) {
    const instance = new FactorySimulation(next);
    engine.current = instance;
    const initial = instance.snapshot();
    setConfig(next); setSnapshot(initial); setPlaying(!initial.complete && !initial.blocked);
  }
  function resetSimulation() { setPlaying(false); engine.current = null; setSnapshot(null); setConfig(null); }

  const validRun = run?.dataset_id === resources?.dataset.id ? run : null;
  const sceneMachines = useMemo<SceneMachine[]>(() => {
    if (!resources) return [];
    const associated = new Set(config ? config.products.flatMap((p) => p.operations.map((op) => op.machine)) : resources.products.find((item) => item.product_code === product)?.machines.map((item) => item.machine_code) ?? []);
    return [...resources.machines].sort((a, b) => a.machine_code.localeCompare(b.machine_code, undefined, { numeric: true })).map((item) => {
      const plan = validRun?.machine_plans.find((entry) => entry.machine_code === item.machine_code && entry.period === period);
      const utilization = plan ? Number(plan.utilization_pct) : null;
      return { code: item.machine_code, associated: associated.has(item.machine_code), utilization: utilization !== null && Number.isFinite(utilization) ? utilization : null };
    });
  }, [resources, product, validRun, period, config]);
  const selectedMachine = resources?.machines.find((item) => item.machine_code === machine);
  const selectedPlan = validRun?.machine_plans.find((item) => item.machine_code === machine && item.period === period);
  const simMachine = snapshot?.machines[machine];
  const units = validRun?.input_snapshot.units as ProjectUnits | undefined;
  const timeUnit = units?.time_unit ? timeLabels[units.time_unit] ?? "Sin confirmar" : "No registradas";
  const busy = snapshot ? Object.values(snapshot.machines).filter((item) => item.processing).length : 0;
  const waiting = snapshot ? Object.values(snapshot.machines).reduce((sum, item) => sum + item.queue.length, 0) : 0;

  return <div className="module-view factory-module">
    <section className="module-hero"><div className="module-hero-copy"><p className="eyebrow">Módulo 09</p><div className="module-title-row"><span><Box size={23} /></span><h1>Simulador 3D de fábrica</h1></div><p>Simula llegadas, procesos y colas de lotes en una fábrica virtual.</p></div></section>
    <section className="data-caveat"><div><strong>Fábrica virtual con tiempo simulado</strong><p>{resources?.simulation ? "Las rutas, ubicaciones y parámetros se cargaron del Excel; sus asignaciones propuestas deben validarse con la fábrica." : "El dataset activo no incluye datos de simulación. Importa y activa el Excel actualizado desde el módulo ETL."} La simulación usa colas FIFO y una operación por máquina. No incluye turnos ni averías; las cifras del optimizador son una referencia agregada.</p></div></section>
    {(error || overviewError || runError) && <section className="resource-state error" role="alert">{error || overviewError || runError}</section>}
    {!resources && !error && <section className="resource-state">Cargando el catálogo de la fábrica…</section>}
    {resources && <>
      <section className="optimization-panel factory-context"><div className="factory-context-heading"><div><h2>Datos de referencia</h2><p>Selecciona una ejecución y período para consultar sus cifras agregadas.</p></div><span>{resources.machines.length} máquinas en el catálogo</span></div><div className="factory-controls"><label>Período<select value={period} onChange={(e) => setPeriod(Number(e.target.value))}>{resources.periods.map((item) => <option key={item} value={item}>{item}</option>)}</select></label><label>Ejecución<select value={runId} onChange={(e) => setRunId(e.target.value)}><option value="">Sin ejecución</option>{overview?.recent_runs.filter((item) => item.status === "succeeded" && item.dataset_id === resources.dataset.id).map((item) => <option key={item.id} value={item.id}>Escenario {item.scenario} · {item.id.slice(0, 8)} · {new Date(item.created_at).toLocaleString("es-PE")}</option>)}</select></label></div><p className="factory-hint">Unidad de tiempo de la ejecución: {timeUnit}. Cambiar esta referencia no modifica una simulación en curso.</p></section>
      <SimulationSetup key={resources.dataset.id} products={resources.products} imported={resources.simulation} selected={product} onSelected={setProduct} locked={Boolean(snapshot)} onStart={startSimulation} />
      <section className="optimization-panel factory-sim-dashboard"><div className="factory-sim-dashboard-head"><div><h2>Estado de la simulación</h2><p>{snapshot?.complete ? "Simulación completada" : snapshot?.blocked ? "Detenida por falta de material" : playing ? "Simulación en marcha" : snapshot ? "Simulación pausada" : "Configura y comienza para ver la producción"}</p></div><div className="factory-stage-actions">{snapshot && !snapshot.complete && !snapshot.blocked && <button type="button" onClick={() => setPlaying(!playing)}>{playing ? <Pause size={15} /> : <Play size={15} />}{playing ? "Pausar" : "Continuar"}</button>}{snapshot && <button type="button" onClick={resetSimulation}><Square size={14} />Reiniciar</button>}<label className="factory-speed">Velocidad<select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}><option value={1}>1×</option><option value={5}>5×</option><option value={20}>20×</option><option value={100}>100×</option></select></label></div></div><div className="factory-sim-metrics"><div><small>Tiempo simulado</small><strong>{snapshot ? format(snapshot.time) : "0"}</strong><span>unidades de tiempo</span></div><div><small>Lotes ingresados</small><strong>{snapshot?.arrived ?? 0}</strong></div><div><small>Máquinas ocupadas</small><strong>{busy}</strong></div><div><small>Lotes en cola</small><strong>{waiting}</strong></div><div><small>Lotes terminados</small><strong>{snapshot?.finished ?? 0}</strong><span>{format(snapshot?.finishedQuantity ?? 0)} unidades de producto</span></div></div>{snapshot && config?.materials?.length ? <p className="factory-hint">Material disponible: {config.materials.map((m) => `${m.code}: ${format(snapshot.materials[m.code] ?? 0)} ${m.unit}`).join(" · ")} · Lotes esperando material: {snapshot.lots.filter((lot) => lot.status === "waiting_material").length}</p> : null}<p className="factory-hint">1× avanza una unidad de tiempo simulado por segundo. La simulación se ejecuta en esta pantalla y se pierde al salir o recargar.</p></section>
      <section className="factory-workspace"><div className="factory-stage-panel"><div className="factory-stage-header"><div><h2>Fábrica 3D</h2><p>Arrastra para girar · rueda para acercar · selecciona una máquina</p></div><div className="factory-stage-actions"><button type="button" onClick={() => setSceneKey((key) => key + 1)}><RotateCcw size={15} />Vista general</button></div></div>
        <div className="factory-canvas"><SceneErrorBoundary key={sceneKey}><FactoryScene machines={sceneMachines} selected={machine} onSelect={setMachine} config={config} snapshot={snapshot} layout={resources.simulation?.machines} /></SceneErrorBoundary></div>
        <div className="factory-legend"><span><i className="associated" />Máquina de la simulación</span><span><i className="unassociated" />Otra máquina</span>{config?.products.map((p, index) => <span key={p.code}><i style={{ background: ["#f5b744", "#62c6b9", "#e98875", "#9d8bd2", "#6498d6"][index % 5] }} />Lote {p.code}</span>)}</div>
        {snapshot && snapshot.lots.length > 150 && <p className="factory-hint">Se muestran hasta 150 lotes en 3D; los indicadores incluyen todos.</p>}
      </div><aside className="factory-detail"><p className="eyebrow">Detalle de máquina</p>{selectedMachine ? <><h2>{selectedMachine.machine_code}</h2><div className="factory-utilization"><span>Estado simulado</span><strong>{simMachine ? simMachine.processing ? "Ocupada" : "Libre" : "Sin simular"}</strong><small>{simMachine?.processing ? `Procesando lote ${simMachine.processing.id} · ${simMachine.processing.product}` : simMachine ? "Esperando lotes" : "Fuera de la simulación"}</small></div><dl className="factory-detail-values"><div><dt>En cola</dt><dd>{simMachine?.queue.length ?? 0} lotes</dd></div>{simMachine?.processing && snapshot && <div><dt>Tiempo restante de operación</dt><dd>{format(Math.max(0, simMachine.processing.endsAt - snapshot.time))} unidades de tiempo</dd></div>}{Boolean(simMachine?.queue.length) && <div><dt>Orden de atención</dt><dd>{simMachine!.queue.slice(0, 5).map((lot) => `${lot.product} #${lot.id}`).join(" → ")}{simMachine!.queue.length > 5 ? "…" : ""}</dd></div>}<div><dt>Operaciones terminadas</dt><dd>{simMachine?.completed ?? 0}</dd></div><div><dt>Utilización de referencia · período {period}</dt><dd>{selectedPlan ? `${format(selectedPlan.utilization_pct)} %` : "Sin datos"}</dd></div></dl><p className="factory-detail-products">Productos asociados: {selectedMachine.products.map((item) => item.product_code).join(", ") || "Sin datos"}</p></> : <p>Selecciona una máquina en la escena o en la lista.</p>}</aside></section>
      <section className="optimization-panel factory-machine-list"><div><h2>Máquinas de la fábrica</h2><p>Selecciona una máquina para ver su estado y cola.</p></div><div className="factory-machine-buttons">{sceneMachines.map((item) => { const current = snapshot?.machines[item.code]; return <button type="button" key={item.code} onClick={() => setMachine(item.code)} aria-pressed={machine === item.code} className={`${machine === item.code ? "selected " : ""}${item.associated ? "associated" : ""}`}><strong>{item.code}</strong><span>{current ? `${current.processing ? "Ocupada" : "Libre"} · ${current.queue.length} en cola` : "Fuera de simulación"}</span></button>; })}</div></section>
    </>}
  </div>;
}
