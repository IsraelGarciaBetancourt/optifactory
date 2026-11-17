"use client";

import { ModuleGuide, ModuleRecovery } from "./ModuleGuide";

import dynamic from "next/dynamic";
import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Box, Pause, Play, RotateCcw, Square } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import { FactorySimulation, type SimulationConfig, type SimulationSnapshot, type TransferEvent } from "../lib/factory-simulation";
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
  const [transfers, setTransfers] = useState<TransferEvent[]>([]);
  const [playing, setPlaying] = useState(false);
  const [playbackDuration, setPlaybackDuration] = useState(60);
  const [validation, setValidation] = useState<{ horizon: number; completion: number } | null>(null);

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
      const delta = Math.max(0, (now - previous) / 1000) * ((validation?.completion ?? 0) / playbackDuration);
      previous = now;
      if (!engine.current) return;
      const next = engine.current.advance(delta);
      setTransfers(engine.current.drainTransfers());
      setSnapshot(next);
      if (next.complete || next.blocked) setPlaying(false);
    }, 100);
    return () => window.clearInterval(timer);
  }, [playing, playbackDuration, validation]);

  function startSimulation(next: SimulationConfig, checked: { horizon: number; completion: number }) {
    const instance = new FactorySimulation(next);
    engine.current = instance;
    const initial = instance.snapshot();
    setTransfers(instance.drainTransfers()); setValidation(checked); setConfig(next); setSnapshot(initial); setPlaying(!initial.complete && !initial.blocked);
  }
  function advanceSimulation() {
    if (!engine.current || !validation) return;
    setPlaying(false);
    setSnapshot(engine.current.advance(validation.horizon / 10));
    setTransfers(engine.current.drainTransfers());
  }
  function resetSimulation() { setPlaying(false); engine.current = null; setSnapshot(null); setConfig(null); setTransfers([]); setValidation(null); }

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
  const planned = useMemo(() => Object.fromEntries((validRun?.product_plans ?? []).filter((item) => item.period === period).map((item) => [item.product_code, Number(item.production)])), [validRun, period]);
  const selectedMachine = resources?.machines.find((item) => item.machine_code === machine);
  const selectedPlan = validRun?.machine_plans.find((item) => item.machine_code === machine && item.period === period);
  const simMachine = snapshot?.machines[machine];
  const units = validRun?.input_snapshot.units as ProjectUnits | undefined;
  const timeUnit = units?.time_unit ? timeLabels[units.time_unit] ?? "Sin confirmar" : "No registradas";
  const busy = snapshot ? Object.values(snapshot.machines).filter((item) => item.processing).length : 0;
  const expectedLots = config?.products.reduce((sum, item) => sum + Math.ceil(item.quantity / item.batchSize), 0) ?? 0;
  const expectedQuantity = config?.products.reduce((sum, item) => sum + item.quantity, 0) ?? 0;
  const selectedProducts = config?.products.filter((item) => item.operations.some((op) => op.machine === machine)).map((item) => item.code) ?? [];
  const waiting = snapshot ? Object.values(snapshot.machines).reduce((sum, item) => sum + item.queue.length, 0) : 0;

  return <div className="module-view factory-module">
    <section className="module-hero"><div className="module-hero-copy"><p className="eyebrow">Módulo 09</p><div className="module-title-row"><span><Box size={23} /></span><h1>Simulador 3D de fábrica</h1></div><p>Explora en 3D cómo podrían avanzar los lotes del plan de producción del módulo 05.</p></div></section>
    <ModuleGuide moduleId="simulation" />
    <section className="data-caveat"><div><strong>Fábrica virtual con tiempo simulado</strong><p>{resources?.simulation ? "Las rutas, ubicaciones y parámetros se cargaron del Excel; sus asignaciones propuestas deben validarse con la fábrica." : "El dataset activo no incluye datos de simulación. Importa y activa el Excel actualizado desde el módulo ETL."} El plan define las cantidades iniciales por producto y periodo. Las llegadas, rutas y lotes son supuestos de la simulación; no son una secuencia calculada por el optimizador. Una cola puede reflejar esos supuestos y no demuestra por sí sola que se necesiten más máquinas.</p></div></section>
    {(error || overviewError || runError) && <section className="resource-state error" role="alert">{error || overviewError || runError}</section>}
    {!resources && !error && <section className="resource-state">Cargando el catálogo de la fábrica…</section>}
    {resources && <>
      <section className="optimization-panel factory-context"><div className="factory-context-heading"><div><p className="eyebrow">Paso 1 · Elige el plan</p><h2>Elige el plan que quieres representar</h2><p>La producción del periodo elegido se usará como cantidad inicial de cada producto.</p></div><span>{resources.machines.length} máquinas en el catálogo</span></div><div className="factory-controls"><label>Periodo del plan<select disabled={Boolean(snapshot)} value={period} onChange={(e) => setPeriod(Number(e.target.value))}>{resources.periods.map((item) => <option key={item} value={item}>{item}</option>)}</select></label><label>Plan de producción<select disabled={Boolean(snapshot)} value={runId} onChange={(e) => setRunId(e.target.value)}><option value="">Selecciona un plan</option>{overview?.recent_runs.filter((item) => item.status === "succeeded" && item.dataset_id === resources.dataset.id).map((item) => <option key={item.id} value={item.id}>Escenario {item.scenario} · {item.id.slice(0, 8)} · {new Date(item.created_at).toLocaleString("es-PE")}</option>)}</select></label></div><p className="factory-hint">Unidad de tiempo registrada en el plan: {timeUnit}. {snapshot ? "Reinicia la simulación para elegir otro plan o periodo." : "Se comprueba que las cantidades coincidan con el plan antes de iniciar."}</p></section>
      {validRun ? <SimulationSetup key={`${resources.dataset.id}:${runId}:${period}`} products={resources.products} imported={resources.simulation} selected={product} onSelected={setProduct} locked={Boolean(snapshot)} planned={planned} machinePlan={validRun.machine_plans.filter((item) => item.period === period)} onStart={startSimulation} /> : <section className="factory-next-step"><strong>Selecciona un plan para continuar</strong><p>Si aún no tienes uno, ejecuta la optimización en el módulo 05.</p></section>}
      <section className="optimization-panel factory-sim-dashboard"><div className="factory-sim-dashboard-head"><div><p className="eyebrow">Paso 3 · Observa el resultado</p><h2>Estado de la simulación</h2><p>{snapshot?.complete ? "Simulación completada" : snapshot?.blocked ? "Detenida por falta de material" : playing ? "Simulación en marcha" : snapshot ? "Simulación pausada" : "Configura y comienza para ver la producción"}</p></div><div className="factory-stage-actions">{snapshot && !snapshot.complete && !snapshot.blocked && <button type="button" onClick={() => setPlaying(!playing)}>{playing ? <Pause size={15} /> : <Play size={15} />}{playing ? "Pausar" : "Continuar"}</button>}{snapshot && !snapshot.complete && !snapshot.blocked && <button type="button" onClick={advanceSimulation}>Avanzar 10 % del periodo</button>}{snapshot && <button type="button" onClick={resetSimulation}><Square size={14} />Terminar y configurar de nuevo</button>}<label className="factory-speed">Duración de reproducción<select value={playbackDuration} onChange={(e) => setPlaybackDuration(Number(e.target.value))}><option value={30}>30 segundos</option><option value={60}>1 minuto</option><option value={120}>2 minutos</option><option value={300}>5 minutos</option></select></label></div></div>{validation && <details className="factory-validation"><summary>Secuencia comprobada para el plan · ver detalle</summary><p>Los lotes terminan en {format(validation.completion)} de {format(validation.horizon)} unidades de tiempo del modelo, bajo el supuesto de una ventana común y máquinas disponibles continuamente. Las cargas por máquina coinciden con el módulo 05. La distribución de tiempo regular y extra no se ha programado por separado.</p></details>}<div className="factory-sim-metrics"><div><small>Avance del periodo</small><strong>{validation && snapshot ? `${format(Math.min(100, snapshot.time / validation.horizon * 100))} %` : "0 %"}</strong><span>{snapshot?.complete ? "Producción terminada" : "Tiempo del modelo transcurrido"}</span></div><div><small>Lotes ingresados</small><strong>{snapshot?.arrived ?? 0}{config ? ` / ${expectedLots}` : ""}</strong></div><div><small>Máquinas ocupadas</small><strong>{busy}</strong></div><div><small>Lotes en cola</small><strong>{waiting}</strong></div><div><small>Lotes terminados</small><strong>{snapshot?.finished ?? 0}{config ? ` / ${expectedLots}` : ""}</strong><span>{format(snapshot?.finishedQuantity ?? 0)}{config ? ` / ${format(expectedQuantity)}` : ""} unidades</span></div></div>{snapshot && snapshot.lots.some((lot) => lot.status === "waiting_material") && <div className="factory-material-warning" role="status"><strong>Hay lotes esperando material</strong><p>La velocidad no añade materiales. Los lotes disponibles seguirán procesándose; al terminar, la simulación se detendrá si los demás siguen esperando. Para probar con más material, termina y configura de nuevo.</p></div>}{snapshot && config?.materials?.length ? <p className="factory-hint">Material disponible: {config.materials.map((m) => `${m.code}: ${format(snapshot.materials[m.code] ?? 0)} ${m.unit}`).join(" · ")} · Lotes esperando material: {snapshot.lots.filter((lot) => lot.status === "waiting_material").length}</p> : null}<p className="factory-hint">La duración de reproducción controla cuánto tarda la animación desde el inicio; no cambia el plan. Un lote terminado ha pasado por toda su ruta.</p></section>
      <section className="factory-workspace"><div className="factory-stage-panel"><div className="factory-stage-header"><div><h2>Recorrido por la fábrica</h2><p>Arrastra para girar · rueda para acercar · selecciona una máquina</p></div><div className="factory-stage-actions"><button type="button" onClick={() => setSceneKey((key) => key + 1)}><RotateCcw size={15} />Vista general</button></div></div>
        <div className="factory-canvas"><SceneErrorBoundary key={sceneKey}><FactoryScene machines={sceneMachines} selected={machine} onSelect={setMachine} config={config} snapshot={snapshot} transfers={transfers} playing={playing} layout={resources.simulation?.machines} /></SceneErrorBoundary></div>
        <div className="factory-legend"><span><i className="associated" />Máquina de la simulación</span><span><i className="unassociated" />Otra máquina</span>{config?.products.map((p, index) => <span key={p.code}><i style={{ background: ["#f5b744", "#62c6b9", "#e98875", "#9d8bd2", "#6498d6"][index % 5] }} />Lote {p.code}</span>)}</div>
        {snapshot && <p className="factory-hint">Para mantener visible el recorrido, la escena muestra hasta 6 lotes por cola y prioriza los que están en movimiento. Los números muestran todos los lotes. Los cubos en movimiento representan traslados recientes, animados más despacio para poder verlos.</p>}
      </div><aside className="factory-detail"><p className="eyebrow">Detalle de máquina</p>{selectedMachine ? <><h2>{selectedMachine.machine_code}</h2><div className="factory-utilization"><span>Estado simulado</span><strong>{simMachine ? simMachine.processing ? "Ocupada" : "Libre" : "Sin simular"}</strong><small>{simMachine?.processing ? `Procesando lote ${simMachine.processing.id} · ${simMachine.processing.product}` : simMachine ? "Esperando lotes" : "Fuera de la simulación"}</small></div><dl className="factory-detail-values"><div><dt>En cola</dt><dd>{simMachine?.queue.length ?? 0} lotes</dd></div>{simMachine?.processing && snapshot && <div><dt>Avance del lote en esta máquina</dt><dd>{format(Math.min(100, Math.max(0, (snapshot.time - simMachine.processing.startedAt) / (simMachine.processing.endsAt - simMachine.processing.startedAt) * 100)))} %</dd></div>}{Boolean(simMachine?.queue.length) && <div><dt>Orden de atención</dt><dd>{simMachine!.queue.slice(0, 5).map((lot) => `${lot.product} #${lot.id}`).join(" → ")}{simMachine!.queue.length > 5 ? "…" : ""}</dd></div>}<div><dt>Lotes procesados en esta máquina</dt><dd>{simMachine?.completed ?? 0}</dd></div><div><dt>Utilización del plan 05 · periodo {period}</dt><dd>{selectedPlan ? `${format(selectedPlan.utilization_pct)} %` : "Sin datos"}</dd></div></dl><p className="factory-detail-products">Productos que pasan por esta máquina en la simulación: {config ? selectedProducts.join(", ") || "ninguno en este plan" : selectedMachine.products.map((item) => item.product_code).join(", ") || "Sin datos"}</p></> : <p>Selecciona una máquina en la escena o en la lista.</p>}</aside></section>
      <section className="optimization-panel factory-machine-list"><div><h2>Máquinas de la fábrica</h2><p>Selecciona una máquina para ver su estado y los lotes que esperan en esta simulación.</p></div><div className="factory-machine-buttons">{sceneMachines.map((item) => { const current = snapshot?.machines[item.code]; return <button type="button" key={item.code} onClick={() => setMachine(item.code)} aria-pressed={machine === item.code} className={`${machine === item.code ? "selected " : ""}${item.associated ? "associated" : ""}`}><strong>{item.code}</strong><span>{current ? `${current.processing ? "Ocupada" : "Libre"} · ${current.queue.length} en cola` : "Fuera de simulación"}</span></button>; })}</div></section>
    </>}
  </div>;
}
