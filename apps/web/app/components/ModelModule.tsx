"use client";

import { ArrowRight, Calculator, Play, Scale } from "lucide-react";
import type { ReactNode } from "react";
import { summarizeBaseCapacity } from "../lib/production-capacity";
import { productionModelVariables } from "../lib/production-model-variables";
import { formatHours } from "../lib/project-units";
import { useActiveProductionResources } from "../lib/use-active-production-resources";
import shared from "./ContextModelModule.module.css";
import styles from "./ModelModule.module.css";

function variable(symbol: string, index?: string, qualifier?: string) {
  return <var>{symbol}{index && <sub>{index}</sub>}{qualifier && <sup>{qualifier}</sup>}</var>;
}

function sum(index: string) {
  return <span>∑<sub>{index}</sub></span>;
}

const objectiveTerms = [
  { label: "Ingresos con contrato", sign: "+", expression: variable("B", undefined, "C") },
  {
    label: "Ingresos sin contrato",
    sign: "+",
    expression: <>{sum("𝒟")} {variable("π", "pnt", "N")} {variable("q", "pnt")}</>,
  },
  {
    label: "Costo de producción",
    sign: "−",
    expression: <>{sum("p,t")} {variable("c", "p")} {variable("x", "pt")}</>,
  },
  {
    label: "Uso regular de máquinas",
    sign: "−",
    expression: <>{sum("m,t")} {variable("g", "m")} {variable("r", "mt")}</>,
  },
  {
    label: "Uso extraordinario de máquinas",
    sign: "−",
    expression: <>{sum("m,t")} {variable("g", "m")} (1 + {variable("δ", "m")}) {variable("o", "mt")}</>,
  },
  {
    label: "Almacenamiento",
    sign: "−",
    expression: <>{variable("h")} {sum("p,t")} {variable("I", "pt")}</>,
  },
  {
    label: "Costo de cambios de formato",
    sign: "−",
    expression: <>{variable("F")} {sum("m,t")} {variable("k", "mt")}</>,
  },
  {
    label: "Mantenimiento",
    sign: "−",
    expression: <>|M| {variable("C", undefined, "mant")}</>,
  },
  {
    label: "Penalización por demanda opcional sin atender",
    sign: "−",
    expression: <>{variable("λ")} {sum("𝒟")} ({variable("d", "pnt", "N")} − {variable("q", "pnt")})</>,
  },
];

const parameters = [
  { symbols: <>{variable("d", "pt", "C")}, {variable("d", "pnt", "N")}, {variable("π", "pnt", "N")}</>, detail: "Demanda contractual y opcional (m), y precio sin contrato (USD/m) del escenario." },
  { symbols: <>{variable("I", "p", "0")}, {variable("L", "p")}, {variable("c", "p")}</>, detail: "Stock inicial, lote mínimo base (m) y costo de producción (USD/m)." },
  { symbols: <>{variable("a", "pm")}, {variable("R", "m1")}, {variable("O", "m1")}</>, detail: "Tiempo de proceso (s/m) y capacidad base regular y extra de la máquina en el primer periodo (s)." },
  { symbols: <>{variable("g", "m")}, {variable("δ", "m")}, {variable("h")}</>, detail: "Tarifa regular (USD/s), recargo extra como fracción y costo de inventario (USD/m por periodo)." },
  { symbols: <>{variable("τ")}, {variable("κ")}, {variable("η")}</>, detail: "Tiempo por cambio de formato (s), multiplicador de lote mínimo y servicio mínimo opcional como fracción." },
  { symbols: <>{variable("F")}, {variable("C", undefined, "mant")}, {variable("λ")}</>, detail: "Costo por cambio de formato (USD), costo fijo de mantenimiento por máquina (USD) y penalización opcional (USD/m)." },
];

function Equation({ children }: { children: ReactNode }) {
  return <p className={styles.equation}>{children}</p>;
}

export function ModelModule({ onNavigate }: { onNavigate: (id: string) => void }) {
  const { source, sourceError } = useActiveProductionResources();
  const capacity = source ? summarizeBaseCapacity(source) : null;
  const capacityRange = capacity && (formatHours(capacity.minTotal) === formatHours(capacity.maxTotal)
    ? formatHours(capacity.minTotal)
    : `${formatHours(capacity.minTotal)} a ${formatHours(capacity.maxTotal)}`);

  return (
    <div className={`module-view ${shared.context} ${styles.model}`}>
      <header className={shared.hero}>
        <div className={shared.heroMain}>
          <div className={shared.intro}>
            <h1>Cómo se calcula el plan</h1>
            <p>El módulo 05 elige qué fabricar, vender y almacenar cada mes para un escenario de demanda. Resuelve un modelo lineal entero mixto (MILP) con Pyomo y HiGHS.</p>
            <button className={shared.primaryAction} type="button" onClick={() => onNavigate("optimization")}>
              Ir al optimizador <ArrowRight size={16} aria-hidden="true" />
            </button>
          </div>
          <section className={shared.objective} aria-labelledby="model-goal">
            <h2 id="model-goal"><Calculator size={19} aria-hidden="true" /> Función objetivo</h2>
            <p>Maximizar el margen en USD.</p>
            <span>El plan cubre toda la demanda contractual de cada cable y mes.</span>
          </section>
        </div>
      </header>

      <section className={shared.section} aria-labelledby="model-variables">
        <h2 id="model-variables">Variables de decisión</h2>
        <p className={styles.lead}>Índices: <var>p</var> es el cable, <var>t</var> el periodo, <var>m</var> la máquina y <var>n</var> el mercado. <var>𝒟</var> reúne las combinaciones de cable, mercado y periodo con demanda opcional registrada.</p>
        <div className={shared.tablePanel}>
          <table className={shared.variables} aria-labelledby="model-variables">
            <thead><tr><th scope="col">Variable</th><th scope="col">Qué decide</th><th scope="col">Dominio y unidad</th></tr></thead>
            <tbody>
              {productionModelVariables.map(({ name, symbol, indices, description, unit }) => (
                <tr key={symbol}>
                  <th scope="row">{name} <span className={shared.symbol}>{variable(symbol, indices)}</span></th>
                  <td>{description}</td>
                  <td>{symbol === "y" ? "0 o 1" : `Continua ≥ 0 (${unit})`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details className={styles.parameters}>
          <summary>Consultar los parámetros de las fórmulas</summary>
          <dl>
            {parameters.map(({ symbols, detail }) => (
              <div key={detail}><dt>{symbols}</dt><dd>{detail}</dd></div>
            ))}
          </dl>
        </details>
      </section>

      <section className={shared.section} aria-labelledby="model-constraints">
        <h2 id="model-constraints">Restricciones del módulo 05</h2>
        <div className={styles.rules}>
          <article className={styles.rule}>
            <h3>Contratos y balance de inventario</h3>
            <Equation>
              <span>{variable("I", "p,t−1")} + {variable("x", "pt")}</span>
              <span>=</span>
              <span>{variable("d", "pt", "C")} + {sum("n")} {variable("q", "pnt")} + {variable("I", "pt")}</span>
            </Equation>
            <p>Para cada cable y periodo, el stock anterior más la producción cubre los pedidos pactados, las ventas opcionales y el stock al cierre. El primer periodo parte del stock inicial {variable("I", "p", "0")}.</p>
          </article>

          <article className={styles.rule}>
            <h3>Ventas sin contrato</h3>
            <Equation>0 ≤ {variable("q", "pnt")} ≤ {variable("d", "pnt", "N")}</Equation>
            <p>El límite se aplica por cable, mercado y periodo. La referencia de solo contratos fija {variable("q", "pnt")} en cero.</p>
            <Equation>{sum("𝒟")} {variable("q", "pnt")} ≥ {variable("η")} {sum("𝒟")} {variable("d", "pnt", "N")}</Equation>
            <p>Para el plan con ventas opcionales, el mínimo global se exige si se configura un servicio positivo y la demanda opcional total es mayor que cero.</p>
          </article>

          <article className={styles.rule}>
            <h3>Activación y tamaño de lote</h3>
            <Equation>
              <span>{variable("x", "pt")} ≤ {variable("U", "pt")} {variable("y", "pt")},</span>
              <span>{variable("x", "pt")} ≥ {variable("κ")} {variable("L", "p")} {variable("y", "pt")}</span>
            </Equation>
            <p>Con {variable("y", "pt")} = 0, la producción es cero. La segunda desigualdad se aplica cuando el lote mínimo está habilitado. {variable("κ")} multiplica el mínimo del Excel.</p>
            <Equation>
              <span>{variable("U", "pt")} = min<sub>m ∈ Mₚ</sub></span>
              <span className={styles.fraction}>
                <span>{variable("R", "m1")} + {variable("O", "m1")}</span>
                <span>{variable("a", "pm")}</span>
              </span>
            </Equation>
            <p>La cota toma la máquina más restrictiva entre las que procesan ese cable ({variable("M", "p")}).</p>
          </article>

          <article className={styles.rule}>
            <h3>Carga y capacidad de máquinas</h3>
            <Equation>
              <span>{variable("r", "mt")} + {variable("o", "mt")} =</span>
              <span>{sum("p ∈ Pₘ")} {variable("a", "pm")} {variable("x", "pt")} + {variable("τ")} {variable("k", "mt")}</span>
            </Equation>
            <Equation>{variable("k", "mt")} ≥ 0, {variable("k", "mt")} ≥ {sum("p ∈ Pₘ")} {variable("y", "pt")} − 1</Equation>
            <p>El 05 reserva como mínimo un cambio por cada formato adicional en la máquina. La secuencia 3D determina los cambios efectivos.</p>
            <Equation>
              <span>{variable("r", "mt")} ≤ {variable("R", "m1")},</span>
              <span>{variable("o", "mt")} ≤ {variable("O", "m1")}</span>
            </Equation>
            <p>Los límites regular y extra usan la capacidad del primer periodo de cada máquina. El 3D comprueba las paradas dentro de la ventana operativa mensual.</p>
            {capacity && source && (
              <div className={styles.capacityExample}>
                <strong>Base del archivo activo · {capacityRange} por máquina</strong>
                <span>{capacity.uniform && `${formatHours(capacity.uniform.regular)} regulares + ${formatHours(capacity.uniform.overtime)} extra · `}
                  Periodo {capacity.period} de {source.dataset.original_filename}</span>
              </div>
            )}
            {!capacity && <p role="status">{sourceError || (source && "Faltan capacidades base en el archivo activo.")}</p>}
          </article>
        </div>
      </section>

      <section className={shared.section} aria-labelledby="model-margin">
        <h2 id="model-margin">Cómo se calcula el margen</h2>
        <div className={styles.marginDefinition}><strong>Maximizar <var>Z</var></strong><span>Ingresos por ventas − costos y penalizaciones configuradas</span></div>
        <div className={shared.tablePanel}>
          <table className={`${shared.variables} ${styles.marginTable}`} aria-labelledby="model-margin">
            <thead><tr><th scope="col">Partida</th><th scope="col">Término en <var>Z</var></th></tr></thead>
            <tbody>
              {objectiveTerms.map(({ label, sign, expression }) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td><span className={sign === "+" ? styles.income : styles.cost}>{sign}</span> {expression}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className={styles.lead}>{variable("B", undefined, "C")} suma los metros pactados por cliente multiplicados por su precio efectivo (precio base × (1 − descuento)). El costo fijo de mantenimiento se aplica una vez al horizonte por máquina. La fórmula mensual usa el mínimo de cambios {variable("k", "mt")}. El margen de la corrida guardada incorpora los cambios y reparaciones de la secuencia verificada. El valor objetivo descuenta además la penalización opcional.</p>
      </section>

      <section className={`${shared.section} ${styles.scope}`} aria-labelledby="model-scope">
        <h2 id="model-scope">Del plan de producción a la simulación</h2>
        <p>El 05 comprueba con el motor del 3D que la secuencia de cada mes termine dentro de 210 h. Guarda la secuencia con sus costos efectivos y compara el objetivo del plan con la cota superior del modelo para certificar el máximo cuando coinciden.</p>
        <nav className={shared.actions} aria-label="Análisis del plan">
          <button type="button" onClick={() => onNavigate("before-after")}><Scale size={16} aria-hidden="true" /> Antes vs. Ahora y escenarios (05B)</button>
          <button type="button" onClick={() => onNavigate("simulation")}><Play size={16} aria-hidden="true" /> Simulador 3D (09)</button>
        </nav>
      </section>
    </div>
  );
}
