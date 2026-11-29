"use client";

import {
  ArrowRight,
  Calculator,
  ClipboardCheck,
  Clock3,
  Factory,
  Layers,
  Ruler,
  Scale,
  Sparkles,
  Target,
  TrendingUp,
  Truck,
  Warehouse,
} from "lucide-react";
import { summarizeBaseCapacity } from "../lib/production-capacity";
import { productionModelVariables } from "../lib/production-model-variables";
import { useActiveProductionResources } from "../lib/use-active-production-resources";
import { formatHours } from "../lib/project-units";
import styles from "./ContextModelModule.module.css";

const formatMeters = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 2 });

const constraints = [
  { title: "Pedidos con contrato", icon: ClipboardCheck, metric: "contracts", description: "Los pedidos pactados de cada cable y mes se cubren con el inventario disponible y la nueva producción." },
  { title: "Balance de inventario", icon: Warehouse, metric: "inventory", description: "El stock al cierre es lo que había al inicio más lo fabricado, menos los metros vendidos con y sin contrato." },
  { title: "Ventas sin contrato", icon: Truck, description: "Las ventas quedan limitadas por la demanda de cada cable, mercado y mes. El usuario puede fijar un mínimo global de atención." },
  { title: "Tamaño de lote", icon: Layers, metric: "lot", description: "Para fabricar un cable, se activa su lote. El mínimo se aplica si está habilitado y el máximo depende de la capacidad de su ruta." },
  { title: "Valores permitidos", icon: Ruler, description: "Las cantidades y los tiempos deben ser cero o positivos. La activación de un lote solo puede valer 0 o 1." },
] as const;

export function ContextModule({ onNavigate }: { onNavigate: (id: string) => void }) {
  const { source, sourceError } = useActiveProductionResources();
  const capacity = source ? summarizeBaseCapacity(source) : null;
  const minLot = source?.summary.min_lot_size;
  const maxLot = source?.summary.max_lot_size;
  const initialInventory = source?.summary.initial_inventory;
  const metrics = {
    contracts: "100 % de la demanda pactada",
    inventory: initialInventory == null ? null : `${formatMeters.format(Number(initialInventory))} m de stock inicial total`,
    lot: minLot == null || maxLot == null ? null : `Mínimo base: ${formatMeters.format(Number(minLot))}${Number(minLot) !== Number(maxLot) ? ` a ${formatMeters.format(Number(maxLot))}` : ""} m`,
  };

  return (
    <div className={`module-view ${styles.context}`}>
      <header className={styles.hero}>
        <div className={styles.heroMain}>
          <div className={styles.intro}>
            <h1>Contexto de la fábrica</h1>
            <p>La fábrica produce cables eléctricos, atiende pedidos por contrato y vende también en mercados abiertos.</p>
            <button className={styles.primaryAction} type="button" onClick={() => onNavigate("etl")}>
              Empezar con mi archivo <ArrowRight size={16} aria-hidden="true" />
            </button>
          </div>
          <section className={styles.objective} aria-labelledby="factory-goal">
            <h2 id="factory-goal"><Target size={19} aria-hidden="true" /> Objetivo del plan</h2>
            <p>Maximizar el margen operativo en USD.</p>
            <span>Ingresos por ventas menos costos, con el 100 % de los pedidos por contrato atendidos.</span>
          </section>
        </div>
        {source && <dl className={styles.facts} aria-label={`Datos de ${source.dataset.original_filename}`}>
          <div><dt>Tipos de cable</dt><dd>{source.summary.product_count}</dd></div>
          <div><dt>Máquinas</dt><dd>{source.summary.machine_count}</dd></div>
          <div><dt>Meses de planificación</dt><dd>{source.summary.period_count}</dd></div>
          <div><dt>Escenarios de demanda</dt><dd>{source.summary.scenario_count ?? "—"}</dd></div>
        </dl>}
      </header>

      <section className={styles.section} aria-labelledby="factory-constraints">
        <h2 id="factory-constraints">Restricciones del plan</h2>
        <ul className={styles.constraints}>
          <li>
            <article className={styles.constraint}>
              <Clock3 size={18} aria-hidden="true" />
              <h3>Capacidad de las máquinas</h3>
              <div className={styles.constraintDetails}>
                {capacity ? <>
                  <strong>{formatHours(capacity.minTotal)}{capacity.maxTotal !== capacity.minTotal && ` a ${formatHours(capacity.maxTotal)}`} por máquina</strong>
                  <p>{capacity.uniform
                    ? `${formatHours(capacity.uniform.regular)} regulares + ${formatHours(capacity.uniform.overtime)} extra`
                    : "El reparto entre horas regulares y extra varía por máquina."}</p>
                  <p>Capacidad base mensual · periodo {capacity.period} de <b>{source?.dataset.original_filename}</b>.</p>
                </> : <>
                  {!source && !sourceError && <p>Consultando el archivo activo…</p>}
                  <p role="status">{sourceError || (source && "El archivo activo tiene datos de capacidad incompletos.")}</p>
                </>}
                <p>Las paradas reducen la capacidad efectiva. Los cambios de formato consumen parte de ella cuando se configuran.</p>
              </div>
            </article>
          </li>
          {constraints.map((constraint) => {
            const { title, icon: Icon, description } = constraint;
            const value = "metric" in constraint ? metrics[constraint.metric] : null;
            return (
              <li key={title}>
                <article className={styles.constraint}>
                  <Icon size={18} aria-hidden="true" />
                  <h3>{title}</h3>
                  <div className={styles.constraintDetails}>
                    {value && <strong>{value}</strong>}
                    <p>{description}</p>
                  </div>
                </article>
              </li>
            );
          })}
        </ul>
      </section>

      <section className={styles.section} aria-labelledby="factory-variables">
        <h2 id="factory-variables">Variables de decisión</h2>
        <div className={styles.tablePanel}>
          <table className={styles.variables} aria-labelledby="factory-variables">
            <thead>
              <tr><th scope="col">Variable</th><th scope="col">Qué decide el modelo</th><th scope="col">Unidad</th></tr>
            </thead>
            <tbody>
              {productionModelVariables.map(({ name, symbol, indices, description, unit }) => (
                <tr key={symbol}>
                  <th scope="row">{name} <span className={styles.symbol}><i>{symbol}</i><sub>{indices}</sub></span></th>
                  <td>{description}</td>
                  <td className={styles.unit}>{unit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className={styles.inputNote}><strong>Datos de entrada.</strong> Demanda, precios, costos, stock inicial, tiempos de proceso y capacidad.</p>
      </section>

      <section className={`${styles.section} ${styles.schedule}`} aria-labelledby="factory-schedule">
        <h2 id="factory-schedule">Del plan mensual al cronograma 3D</h2>
        <dl className={styles.checks}>
          <div>
            <dt>05 · Optimización</dt>
            <dd>Comprueba la carga total de cada máquina en el mes. La carga se calcula multiplicando los metros de cada cable por sus segundos de proceso por metro y sumando el tiempo de preparación configurado.</dd>
          </div>
          <div>
            <dt>09 · Simulador 3D</dt>
            <dd>Calcula cuándo termina el último lote, con colas, traslados, cambios y paradas. Su ventana operativa usa la menor capacidad total entre las máquinas participantes.</dd>
          </div>
        </dl>
        <p className={styles.capacity}>El modelo repite la capacidad base del primer periodo de cada máquina. El 3D comprueba la secuencia del periodo seleccionado con la capacidad de su corrida.</p>
      </section>

      <nav className={styles.actions} aria-label="Accesos desde el contexto de la fábrica">
        <button type="button" onClick={() => onNavigate("model")}><Calculator size={16} aria-hidden="true" /> Ver formulación matemática</button>
        <button type="button" onClick={() => onNavigate("optimization")}><Sparkles size={16} aria-hidden="true" /> Optimizar (05)</button>
        <button type="button" onClick={() => onNavigate("before-after")}><Scale size={16} aria-hidden="true" /> Antes vs. Ahora (05B)</button>
        <button type="button" onClick={() => onNavigate("planning")}><Factory size={16} aria-hidden="true" /> Maquinaria (06)</button>
        <button type="button" onClick={() => onNavigate("inventory")}><TrendingUp size={16} aria-hidden="true" /> Inventarios (07)</button>
      </nav>
    </div>
  );
}
