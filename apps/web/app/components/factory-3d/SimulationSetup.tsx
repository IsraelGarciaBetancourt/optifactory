"use client";

import { useState } from "react";
import { checkPlanSchedule, fitInitialBatchSizes, buildPlanSchedule, proposeStageAssignments, validateSimulation, type SimulationConfig } from "../../lib/factory-simulation";
import type { OptimizationMachinePlan } from "../../lib/production-optimization-types";
import type { ImportedSimulation, ProductResource } from "../../lib/production-resources-types";

type Draft = { included: boolean; quantity: string; batchSize: string; arrivalInterval: string; firstArrival: string; machines: Record<string, string> };
type Props = { products: ProductResource[]; imported?: ImportedSimulation | null; selected: string; onSelected: (code: string) => void; locked: boolean; planned: Record<string, number>; machinePlan: OptimizationMachinePlan[]; onStart: (config: SimulationConfig, validation: { horizon: number; completion: number }) => void };

export function SimulationSetup({ products, imported, selected, onSelected, locked, planned, machinePlan, onStart }: Props) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() => {
    const active = products.filter((p) => (planned[p.product_code] ?? 0) > 0);
    const sizes = fitInitialBatchSizes(active.map((p) => ({ quantity: planned[p.product_code], batchSize: Number(imported?.products.find((item) => item.code === p.product_code)?.batchSize ?? 1) })), imported?.maxLots ?? 500);
    const adjusted = new Map(active.map((p, index) => [p.product_code, sizes[index]]));
    return Object.fromEntries(products.map((p) => {
      const source = imported?.products.find((item) => item.code === p.product_code);
      const assignedMachines = source?.operations?.length
        ? Object.fromEntries(source.operations.map((op) => [`${op.order}:${op.stage}`, op.machine]))
        : proposeStageAssignments(p.route, p.machines);
      return [p.product_code, { included: (planned[p.product_code] ?? 0) > 0, quantity: String(planned[p.product_code] ?? 0), batchSize: String(adjusted.get(p.product_code) ?? source?.batchSize ?? 1), arrivalInterval: String(source?.arrivalInterval ?? 1), firstArrival: String(source?.firstArrival ?? 0), machines: assignedMachines }];
    }));
  });
  const [limitMaterials, setLimitMaterials] = useState(false);
  const [materialStock, setMaterialStock] = useState<Record<string, string>>(() => Object.fromEntries((imported?.materials ?? []).map((m) => [m.code, String(m.stock)])));
  const [transport, setTransport] = useState(String(imported?.transportTime ?? 1));
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const product = products.find((p) => p.product_code === selected);
  const draft = drafts[selected];
  const update = (patch: Partial<Draft>) => setDrafts((current) => ({ ...current, [selected]: { ...current[selected], ...patch } }));
  const included = products.filter((p) => drafts[p.product_code]?.included);
  const materialNeeds = (imported?.materials ?? []).map((m) => ({ code: m.code, unit: m.unit, stock: Number(materialStock[m.code]), needed: included.reduce((sum, p) => { const recipe = imported?.products.find((item) => item.code === p.product_code)?.materials.find((item) => item.material === m.code); return sum + Number(drafts[p.product_code].quantity) * Number(recipe?.perUnit ?? 0); }, 0) }));
  const shortages = materialNeeds.filter((m) => Number.isFinite(m.stock) && m.stock < m.needed);
  function start() {
    if (limitMaterials && Object.values(materialStock).some((value) => value.trim() === "")) { setError("Indica la cantidad disponible de cada material."); setExpanded(true); return; }
    const config: SimulationConfig = {
      transportTime: Number(transport),
      maxLots: imported?.maxLots,
      materials: limitMaterials ? imported?.materials.map((m) => ({ code: m.code, stock: Number(materialStock[m.code]), unit: m.unit })) : undefined,
      products: included.map((p) => {
        const d = drafts[p.product_code];
        const source = imported?.products.find((item) => item.code === p.product_code);
        const ordered = [...p.route].sort((a, b) => a.sequence_order - b.sequence_order);
        return { code: p.product_code, quantity: Number(d.quantity), batchSize: Number(d.batchSize), arrivalInterval: Number(d.arrivalInterval), firstArrival: Number(d.firstArrival), materials: limitMaterials ? source?.materials.map((m) => ({ material: m.material, perUnit: Number(m.perUnit) })) : undefined, operations: ordered.map((stage, index) => {
          const machine = d.machines[`${stage.sequence_order}:${stage.stage}`] ?? "";
          const match = p.machines.find((m) => m.machine_code === machine);
          const original = source?.operations.find((op) => op.stage === stage.stage && op.order === stage.sequence_order);
          const nextStage = ordered[index + 1];
          const nextOriginal = nextStage && source?.operations.find((op) => op.stage === nextStage.stage && op.order === nextStage.sequence_order);
          const matches = original?.machine === machine && nextStage && nextOriginal?.machine === d.machines[`${nextStage.sequence_order}:${nextStage.stage}`];
          return { stage: stage.stage, machine, timePerUnit: match?.production_time == null ? 0 : Number(match.production_time), transferTime: matches && original?.transferTime != null ? Number(original.transferTime) : undefined };
        }) };
      }),
    };
    const resolvedConfig = buildPlanSchedule(config);
    const issue = validateSimulation(resolvedConfig);
    setError(issue ?? "");
    if (issue) { setExpanded(true); return; }
    const changedProduct = Array.from(new Set([...products.map((p) => p.product_code), ...Object.keys(planned)])).find((code) => Math.abs((drafts[code]?.included ? Number(drafts[code].quantity) : 0) - (planned[code] ?? 0)) > 0.000001);
    if (changedProduct) { setError(`La cantidad de ${changedProduct} no coincide con el plan del módulo 05. Restablécela para comprobar esta ejecución.`); setExpanded(true); return; }
    const check = checkPlanSchedule(resolvedConfig, machinePlan);
    if (check.error || check.completion === null) { setError(check.error ?? "No se pudo comprobar la secuencia."); setExpanded(true); return; }
    onStart(resolvedConfig, { horizon: check.horizon, completion: check.completion });
  }
  return <section className="optimization-panel factory-sim-setup">
    <div className="factory-context-heading"><div><p className="eyebrow">Paso 2 · Prepara la simulación</p><h2>{imported ? "Prepara los lotes" : "Prepara la simulación"}</h2><p>{imported ? "Las cantidades provienen del plan seleccionado. El Excel aporta las rutas y tiempos de proceso; las asignaciones son propuestas." : "Las cantidades provienen del plan seleccionado. Completa los datos de llegada y asigna máquinas para cada etapa."}</p></div><span>{imported ? `${included.length} productos incluidos` : "Dataset sin rutas"}</span></div>
    <p className="factory-lot-summary">Se calcula una propuesta de lotes a partir de las cantidades del plan. Antes de iniciar se comprueba que termine en la ventana supuesta y que la carga coincida con el módulo 05.</p>
    {limitMaterials && shortages.length > 0 && <div className="factory-material-warning" role="status"><strong>Los materiales no alcanzan para todo el plan</strong><p>{shortages.map((m) => `${m.code}: disponible ${m.stock.toLocaleString("es-PE")}, necesario ${m.needed.toLocaleString("es-PE", { maximumFractionDigits: 2 })} ${m.unit}`).join(" · ")}. Los lotes que no tengan material quedarán esperando; no hay reposición automática.</p><p>Abre «Revisar productos y rutas» para cambiar el material inicial de esta simulación.</p></div>}
    {!limitMaterials && <p className="factory-sim-explainer">Materiales: se supone disponibilidad suficiente para el plan. Puedes activar un límite en los ajustes.</p>}
    {!imported && (
      <div className="factory-material-warning" role="status" style={{ marginTop: 10 }}>
        <strong>Asignación automática de rutas</strong>
        <p>El Excel no incluye hojas de simulación; se propuso la asignación etapa ↔ máquina por orden. Revísala en Configurar manualmente.</p>
      </div>
    )}
    <div className="factory-sim-start">
      <button type="button" className="optimization-run-button" disabled={locked || included.length === 0} onClick={start}>Iniciar simulación</button>
      <span>{locked ? "Reinicia para cambiar los datos." : included.length === 0 ? "El plan no produce en este periodo; elige otro." : "Revisa las cantidades y supuestos antes de iniciar."}</span>
    </div>
    <details className="factory-sim-advanced" open={expanded} onToggle={(event) => setExpanded(event.currentTarget.open)}><summary>{imported ? "Revisar productos y rutas" : "Configurar manualmente"}</summary>
    <div className="factory-controls"><label>Producto a configurar<select value={selected} onChange={(e) => onSelected(e.target.value)}>{products.map((p) => <option key={p.product_code} value={p.product_code}>{p.product_code}</option>)}</select></label><label>{imported ? "Traslado de entrada y por defecto" : "Traslado entre máquinas"} (tiempo simulado)<input type="number" min="0.000001" step="any" value={transport} disabled={locked} onChange={(e) => setTransport(e.target.value)} /></label></div>
    {product && draft && <><label className="factory-sim-include"><input type="checkbox" checked={draft.included} disabled={locked} onChange={(e) => update({ included: e.target.checked })} /> Incluir producto {product.product_code}</label>
      {draft.included && <><div className="factory-controls factory-sim-numbers"><label>Cantidad a simular<input type="number" min="0.000001" step="any" value={draft.quantity} disabled={locked} onChange={(e) => update({ quantity: e.target.value })} /></label></div>
        <div className="factory-sim-stages">{[...product.route].sort((a, b) => a.sequence_order - b.sequence_order).map((stage, index) => {
          const key = `${stage.sequence_order}:${stage.stage}`; const code = draft.machines[key] ?? "";
          const current = product.machines.find((m) => m.machine_code === code);
          return <label key={key}><span>{index + 1}. Etapa {stage.stage}</span><select value={code} disabled={locked} onChange={(e) => update({ machines: { ...draft.machines, [key]: e.target.value } })}><option value="">Seleccionar máquina</option>{product.machines.filter((m) => m.production_time != null && Number(m.production_time) > 0).map((m) => <option key={m.machine_code} value={m.machine_code}>{m.machine_code}</option>)}</select><small>{current ? `Tiempo por unidad: ${current.production_time}` : "Asignación necesaria"}</small></label>;
        })}</div>{!product.route.length && <p className="factory-hint">Este producto no tiene etapas registradas.</p>}</>}
    </>}
    <p className="factory-sim-explainer">Las cantidades deben coincidir con el plan elegido para poder verificar la simulación. Las asignaciones de máquinas son propuestas del Excel. El tamaño de los lotes y sus llegadas se calculan para construir una secuencia verificable; no son registros reales. El tiempo de cada operación usa el tiempo del catálogo multiplicado por la cantidad del lote. Las máquinas atienden un lote a la vez, en orden de llegada. {imported ? "Se usan los traslados por tramo importados; si cambias una máquina, los tramos afectados usan el traslado general." : ""}</p>
    {materialNeeds.length > 0 && <div className="factory-materials"><h3>Disponibilidad de material</h3><p>Por defecto se supone material suficiente para representar el plan del módulo 05. El modelo no calcula compras ni valida existencias de materia prima.</p><label className="factory-material-toggle"><input type="checkbox" checked={limitMaterials} disabled={locked} onChange={(e) => setLimitMaterials(e.target.checked)} /> Limitar material con los datos de simulación del Excel</label>{limitMaterials && <p>Estos datos pueden ser ilustrativos. Cambiarlos solo afecta esta simulación.</p>}{limitMaterials && materialNeeds.map((m) => <label key={m.code}>{m.code} · {m.unit}<input type="number" min="0" step="any" value={materialStock[m.code]} disabled={locked} onChange={(e) => setMaterialStock((current) => ({ ...current, [m.code]: e.target.value }))} /><small>Necesario para las cantidades seleccionadas: {m.needed.toLocaleString("es-PE", { maximumFractionDigits: 2 })}</small></label>)}</div>}
    </details>
    {error && <p className="factory-sim-error" role="alert">{error}</p>}
  </section>;
}
