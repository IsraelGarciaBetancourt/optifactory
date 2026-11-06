"use client";

import { useState } from "react";
import { validateSimulation, type SimulationConfig } from "../../lib/factory-simulation";
import type { ImportedSimulation, ProductResource } from "../../lib/production-resources-types";

type Draft = { included: boolean; quantity: string; batchSize: string; arrivalInterval: string; firstArrival: string; machines: Record<string, string> };
type Props = { products: ProductResource[]; imported?: ImportedSimulation | null; selected: string; onSelected: (code: string) => void; locked: boolean; onStart: (config: SimulationConfig) => void };

export function SimulationSetup({ products, imported, selected, onSelected, locked, onStart }: Props) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() => Object.fromEntries(products.map((p, index) => {
    const source = imported?.products.find((item) => item.code === p.product_code);
    return [p.product_code, { included: source?.enabled ?? index === 0, quantity: String(source?.quantity ?? 20), batchSize: String(source?.batchSize ?? 1), arrivalInterval: String(source?.arrivalInterval ?? 1), firstArrival: String(source?.firstArrival ?? 0), machines: Object.fromEntries((source?.operations ?? []).map((op) => [`${op.order}:${op.stage}`, op.machine])) }];
  })));
  const [transport, setTransport] = useState(String(imported?.transportTime ?? 1));
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const product = products.find((p) => p.product_code === selected);
  const draft = drafts[selected];
  const update = (patch: Partial<Draft>) => setDrafts((current) => ({ ...current, [selected]: { ...current[selected], ...patch } }));
  const included = products.filter((p) => drafts[p.product_code]?.included);
  function start() {
    const config: SimulationConfig = {
      transportTime: Number(transport),
      maxLots: imported?.maxLots,
      materials: imported?.materials.map((m) => ({ code: m.code, stock: Number(m.stock), unit: m.unit })),
      products: included.map((p) => {
        const d = drafts[p.product_code];
        const source = imported?.products.find((item) => item.code === p.product_code);
        const ordered = [...p.route].sort((a, b) => a.sequence_order - b.sequence_order);
        return { code: p.product_code, quantity: Number(d.quantity), batchSize: Number(d.batchSize), arrivalInterval: Number(d.arrivalInterval), firstArrival: Number(d.firstArrival), materials: source?.materials.map((m) => ({ material: m.material, perUnit: Number(m.perUnit) })), operations: ordered.map((stage, index) => {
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
    const issue = validateSimulation(config);
    setError(issue ?? "");
    if (issue) setExpanded(true);
    else onStart(config);
  }
  return <section className="optimization-panel factory-sim-setup">
    <div className="factory-context-heading"><div><h2>{imported ? "Simulación con datos del Excel" : "Faltan datos de simulación"}</h2><p>{imported ? "Las rutas, las máquinas y las llegadas ya están cargadas desde el dataset activo." : "El dataset activo no contiene rutas de simulación. Importa y activa el Excel actualizado desde el módulo ETL."}</p></div><span>{imported ? `${included.length} productos incluidos` : "Dataset sin rutas"}</span></div>
    {imported && <div className="factory-sim-start"><button type="button" className="optimization-run-button" disabled={locked} onClick={start}>Iniciar simulación</button><span>{locked ? "Reinicia para cambiar los datos." : "Puedes iniciar directamente o revisar los datos importados."}</span></div>}
    <details className="factory-sim-advanced" open={expanded} onToggle={(event) => setExpanded(event.currentTarget.open)}><summary>{imported ? "Ver o ajustar datos de simulación" : "Configurar manualmente"}</summary>
    <div className="factory-controls"><label>Producto a configurar<select value={selected} onChange={(e) => onSelected(e.target.value)}>{products.map((p) => <option key={p.product_code} value={p.product_code}>{p.product_code}</option>)}</select></label><label>{imported ? "Traslado de entrada y por defecto" : "Traslado entre máquinas"} (tiempo simulado)<input type="number" min="0.000001" step="any" value={transport} disabled={locked} onChange={(e) => setTransport(e.target.value)} /></label></div>
    {product && draft && <><label className="factory-sim-include"><input type="checkbox" checked={draft.included} disabled={locked} onChange={(e) => update({ included: e.target.checked })} /> Incluir producto {product.product_code}</label>
      {draft.included && <><div className="factory-controls factory-sim-numbers"><label>Cantidad total<input type="number" min="0.000001" step="any" value={draft.quantity} disabled={locked} onChange={(e) => update({ quantity: e.target.value })} /></label><label>Cantidad por lote<input type="number" min="0.000001" step="any" value={draft.batchSize} disabled={locked} onChange={(e) => update({ batchSize: e.target.value })} /></label><label>Tiempo entre llegadas<input type="number" min="0.000001" step="any" value={draft.arrivalInterval} disabled={locked} onChange={(e) => update({ arrivalInterval: e.target.value })} /></label><label>Primera llegada<input type="number" min="0" step="any" value={draft.firstArrival} disabled={locked} onChange={(e) => update({ firstArrival: e.target.value })} /></label></div>
        <div className="factory-sim-stages">{[...product.route].sort((a, b) => a.sequence_order - b.sequence_order).map((stage, index) => {
          const key = `${stage.sequence_order}:${stage.stage}`; const code = draft.machines[key] ?? "";
          const current = product.machines.find((m) => m.machine_code === code);
          return <label key={key}><span>{index + 1}. Etapa {stage.stage}</span><select value={code} disabled={locked} onChange={(e) => update({ machines: { ...draft.machines, [key]: e.target.value } })}><option value="">Seleccionar máquina</option>{product.machines.filter((m) => m.production_time != null && Number(m.production_time) > 0).map((m) => <option key={m.machine_code} value={m.machine_code}>{m.machine_code}</option>)}</select><small>{current ? `Tiempo por unidad: ${current.production_time}` : "Asignación necesaria"}</small></label>;
        })}</div>{!product.route.length && <p className="factory-hint">Este producto no tiene etapas registradas.</p>}</>}
    </>}
    <p className="factory-sim-explainer">Las asignaciones, cantidades y llegadas son supuestos de esta simulación. El tiempo de cada operación usa el tiempo del catálogo multiplicado por la cantidad del lote. Las máquinas atienden un lote a la vez, en orden de llegada. {imported ? "Se usan los traslados por tramo importados; si cambias una máquina, los tramos afectados usan el traslado general." : ""}</p>
    {imported && <p className="factory-sim-explainer">Materiales iniciales: {imported.materials.map((m) => `${m.code}: ${m.stock} ${m.unit}`).join(" · ")}. Se descuentan según los consumos del Excel.</p>}
    {!imported && <button type="button" className="optimization-run-button" disabled={locked} onClick={start}>Iniciar simulación manual</button>}
    </details>
    {error && <p className="factory-sim-error" role="alert">{error}</p>}
  </section>;
}
