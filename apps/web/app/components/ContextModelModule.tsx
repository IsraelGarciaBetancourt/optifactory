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
import { useActiveProductionResources } from "../lib/use-active-production-resources";
import { formatHours } from "../lib/project-units";
import styles from "./ContextModelModule.module.css";

const formatMeters = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 2 });

const planningChallenges = [
  { title: "Pedidos con contrato", icon: ClipboardCheck, metric: "contracts", description: "Compromisos pactados de entrega por cable y mes que deben cubrirse al 100 % con inventario previo y nueva producción." },
  { title: "Balance de inventario", icon: Warehouse, metric: "inventory", description: "Anticipar producción en meses de menor carga permite absorber picos estacionales, pagando costo de almacenamiento mensual." },
  { title: "Demanda opcional multimercado", icon: Truck, description: "Pedidos sin contrato con precios diferenciados por mercado y mes; el modelo decide selectivamente cuáles atender según margen." },
  { title: "Lotes mínimos y cambios de formato", icon: Layers, metric: "lot", description: "Activar un cable implica respetar su lote mínimo y asumir tiempos/costos de preparación al cambiar de formato en máquina." },
  { title: "Equilibrio horas regulares vs. extra", icon: Ruler, description: "Exceder la capacidad regular obliga a usar horas extraordinarias con sobrecosto y puede comprometer la ventana operativa." },
] as const;

const abrEthicsMatrix = [
  {
    dimension: "Energía y emisiones",
    included: "Se mide indirectamente mediante horas de uso regular y extraordinario por máquina.",
    limitation: "No se modelan kWh, tarifas eléctricas ni kg de CO₂ porque el archivo maestro no provee factores energéticos ni de emisión.",
  },
  {
    dimension: "Materiales y mermas",
    included: "El costo unitario agregado c_p del Excel captura el costo por metro fabricado.",
    limitation: "No existe BOM desagregado (cobre, PVC, aislantes) ni tasa de merma física por cambio de formato en el dataset base.",
  },
  {
    dimension: "Seguridad laboral y horas extra",
    included: "Cada máquina respeta límites separados de tiempo regular R_m1 y extraordinario O_m1, más ventana mensual de 210 h.",
    limitation: "No se modelan turnos nominales, fatiga de operarios ni normativas laborales específicas por planta.",
  },
  {
    dimension: "Compromisos comerciales y transparencia",
    included: "Cumplimiento contractual obligatorio del 100 % en M05; cualquier faltante en referencia convencional o estocástico se reporta explícitamente sin inventar compras externas.",
    limitation: "Los márgenes son resultados modelados del caso académico, no estados financieros auditados ni ganancias históricas reales.",
  },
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
            <p className="eyebrow">1. La empresa y su actividad · Caso académico</p>
            <h1>Contexto de la fábrica de cables</h1>
            <p>
              OptiFactory modela la planificación táctica y operativa de una planta manufacturera de cables eléctricos
              que atiende simultáneamente contratos obligatorios y demanda opcional en múltiples mercados a lo largo de
              un horizonte multipedido.
            </p>
            <button className={styles.primaryAction} type="button" onClick={() => onNavigate("etl")}>
              Cargar o revisar datos maestros (01) <ArrowRight size={16} aria-hidden="true" />
            </button>
          </div>
          <section className={styles.objective} aria-labelledby="factory-goal">
            <h2 id="factory-goal"><Target size={19} aria-hidden="true" /> 4. Objetivo económico</h2>
            <p>Maximizar el margen operativo modelado (USD).</p>
            <span>Ingresos contractuales y opcionales menos costos de producción, máquinas, inventario, setup y mantenimiento, cumpliendo el 100 % de los contratos.</span>
          </section>
        </div>
        {source && <dl className={styles.facts} aria-label={`Datos de ${source.dataset.original_filename}`}>
          <div><dt>Tipos de cable</dt><dd>{source.summary.product_count}</dd></div>
          <div><dt>Máquinas en catálogo</dt><dd>{source.summary.machine_count}</dd></div>
          <div><dt>Periodos mensuales</dt><dd>{source.summary.period_count}</dd></div>
          <div><dt>Escenarios de demanda</dt><dd>{source.summary.scenario_count ?? "—"}</dd></div>
        </dl>}
      </header>

      <section className={styles.section} aria-labelledby="factory-process">
        <h2 id="factory-process">2. El proceso productivo y 3. El problema de planificación</h2>
        <ul className={styles.constraints}>
          <li>
            <article className={styles.constraint}>
              <Clock3 size={18} aria-hidden="true" />
              <h3>Capacidad de máquinas y rutas</h3>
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
                <p>Cada cable recorre una ruta secuencial de máquinas con tiempos de proceso específicos (s/m) dentro de una ventana de programación de 210 h/mes.</p>
              </div>
            </article>
          </li>
          {planningChallenges.map((constraint) => {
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

      <section className={`${styles.section} ${styles.schedule}`} aria-labelledby="factory-solution">
        <h2 id="factory-solution">5. La solución propuesta: OptiFactory (MILP + Simulación DES)</h2>
        <dl className={styles.checks}>
          <div>
            <dt>Capa 1 · Optimización MILP (Módulo 05)</dt>
            <dd>Resuelve un programa lineal entero mixto con Pyomo y HiGHS para determinar cantidades óptimas, ventas opcionales, inventarios y uso de capacidad (Z_A).</dd>
          </div>
          <div>
            <dt>Capa 2 · Validación de Secuencias y Simulación 3D (Módulo 09)</dt>
            <dd>Verifica mediante eventos discretos (DES) que los lotes de cada mes completen dentro de la ventana de 210 h con sus cambios de formato y paradas, obteniendo el margen efectivo (M_seq y Z_ef).</dd>
          </div>
        </dl>
        <p className={styles.capacity}>
          <strong>Rol del asistente IA:</strong> Kusky IA únicamente explica y consulta evidencia numérica ya calculada y persistida; nunca decide planes de producción ni sustituye al solver matemático.
        </p>
      </section>

      <section className={styles.section} aria-labelledby="factory-abr">
        <h2 id="factory-abr">6. Alcance, supuestos y matriz de ética, sostenibilidad y límites (ABR)</h2>
        <div className={styles.tablePanel}>
          <table className={styles.variables} aria-labelledby="factory-abr">
            <thead>
              <tr>
                <th scope="col">Dimensión</th>
                <th scope="col">Qué cubre OptiFactory con datos verificados</th>
                <th scope="col">Límite metodológico explícito (sin datos inventados)</th>
              </tr>
            </thead>
            <tbody>
              {abrEthicsMatrix.map((row) => (
                <tr key={row.dimension}>
                  <th scope="row">{row.dimension}</th>
                  <td>{row.included}</td>
                  <td>{row.limitation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <nav className={styles.actions} aria-label="Accesos desde el contexto de la fábrica">
        <button type="button" onClick={() => onNavigate("model")}><Calculator size={16} aria-hidden="true" /> Ver formulación matemática (04)</button>
        <button type="button" onClick={() => onNavigate("optimization")}><Sparkles size={16} aria-hidden="true" /> Optimizar plan (05)</button>
        <button type="button" onClick={() => onNavigate("before-after")}><Scale size={16} aria-hidden="true" /> Antes vs. Después (05B)</button>
        <button type="button" onClick={() => onNavigate("planning")}><Factory size={16} aria-hidden="true" /> Maquinaria (06)</button>
        <button type="button" onClick={() => onNavigate("inventory")}><TrendingUp size={16} aria-hidden="true" /> Inventarios (07)</button>
      </nav>
    </div>
  );
}
