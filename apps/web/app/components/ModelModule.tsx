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

      <section className={shared.section} aria-labelledby="model-indices">
        <h2 id="model-indices">1. Índices, conjuntos y parámetros</h2>
        <p className={styles.lead}>
          Conjuntos: <var>P</var> (cables <var>p</var>), <var>T</var> (periodos mensuales <var>t</var>),{" "}
          <var>M</var> (máquinas <var>m</var>), <var>N</var> (mercados opcionales <var>n</var>),{" "}
          <var>M<sub>p</sub></var> (máquinas de la ruta del cable <var>p</var>),{" "}
          <var>P<sub>m</sub></var> (cables procesados en la máquina <var>m</var>) y{" "}
          <var>𝒟</var> (tuplas <var>(p, n, t)</var> con demanda opcional registrada).
        </p>
        <div className={shared.tablePanel}>
          <table className={shared.variables} aria-labelledby="model-indices">
            <thead><tr><th scope="col">Parámetros</th><th scope="col">Significado, unidad y procedencia</th></tr></thead>
            <tbody>
              {parameters.map(({ symbols, detail }) => (
                <tr key={detail}>
                  <th scope="row">{symbols}</th>
                  <td>{detail}</td>
                </tr>
              ))}
              <tr>
                <th scope="row">{variable("W", undefined, "ef")}</th>
                <td>Ventana operativa de programación mensual (210 h = 756,000 s en modo integrado; supuesto de programación, no rolling horizon).</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className={styles.lead}>
          <strong>Nota de costos:</strong> {variable("c", "p")} representa el costo unitario agregado de producción proveniente del Excel (USD/m);
          su composición interna (materia prima, personal, energía o maquinaria) no está desagregada en la fuente. Las tarifas de máquina se interpretan como cargos separados por uso: su independencia del costo unitario es un supuesto académico pendiente de validación empresarial. No se agregan materiales ni salarios inventados.
        </p>
      </section>

      <section className={shared.section} aria-labelledby="model-variables">
        <h2 id="model-variables">2. Variables de decisión</h2>
        <div className={shared.tablePanel}>
          <table className={shared.variables} aria-labelledby="model-variables">
            <thead><tr><th scope="col">Variable</th><th scope="col">Qué decide el modelo</th><th scope="col">Unidad</th></tr></thead>
            <tbody>
              {productionModelVariables.map(({ name, symbol, indices, description, unit }) => (
                <tr key={symbol}>
                  <th scope="row">{name} <span className={shared.symbol}>{variable(symbol, indices)}</span></th>
                  <td>{description}</td>
                  <td>{unit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className={shared.section} aria-labelledby="model-margin">
        <h2 id="model-margin">3. Función objetivo — F.O. → MAX(Z<sub>A</sub>)</h2>
        <div className={styles.marginDefinition}>
          <strong>Maximizar <var>Z<sub>A</sub></var> = <var>M<sub>A</sub></var> − <var>P<sub>N</sub></var></strong>
          <span>Margen agregado MILP (<var>M<sub>A</sub></var>) menos penalización por demanda opcional no atendida (<var>P<sub>N</sub></var>)</span>
        </div>
        <div className={shared.tablePanel}>
          <table className={`${shared.variables} ${styles.marginTable}`} aria-labelledby="model-margin">
            <thead><tr><th scope="col">Partida</th><th scope="col">Término en <var>Z<sub>A</sub></var></th></tr></thead>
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
        <p className={styles.lead}>
          <strong>Diferencia entre objetivo agregado (<var>Z<sub>A</sub></var>) y margen efectivo (<var>M<sub>seq</sub></var>, <var>Z<sub>ef</sub></var>):</strong>{" "}
          en modo integrado (MILP + DES), el solver optimiza <var>Z<sub>A</sub></var> usando la cota inferior de cambios {variable("k", "mt")};
          luego el simulador de eventos discretos evalúa la secuencia factible por mes, obteniendo costos efectivos de máquina, cambios reales y reparaciones por falla,
          lo que produce el margen efectivo <var>M<sub>seq</sub></var> y el resultado efectivo penalizado{" "}
          <var>Z<sub>ef</sub> = M<sub>seq</sub> − P<sub>N</sub></var>, con reconciliación exacta{" "}
          <var>Z<sub>A</sub> − Z<sub>ef</sub> = ΔC<sub>maq</sub> + ΔC<sub>setup</sub> + C<sub>rep</sub></var>.
          En modo correctivo integrado, {variable("C", undefined, "mant")} = 0 USD/máquina para no duplicar el cobro de las reparaciones simuladas.
        </p>
      </section>

      <section className={shared.section} aria-labelledby="model-constraints">
        <h2 id="model-constraints">4. Restricciones — s.t.</h2>
        <div className={styles.rules}>
          <article className={styles.rule}>
            <h3>A. Contratos obligatorios y balance de inventario (∀ p ∈ P, t ∈ T)</h3>
            <Equation>
              <span>{variable("I", "p,t−1")} + {variable("x", "pt")}</span>
              <span>=</span>
              <span>{variable("d", "pt", "C")} + {sum("n:(p,n,t)∈𝒟")} {variable("q", "pnt")} + {variable("I", "pt")}</span>
            </Equation>
            <p>El primer periodo parte del stock inicial {variable("I", "p", "0")}. Garantiza el cumplimiento del 100 % de la demanda contractual {variable("d", "pt", "C")}.</p>
          </article>

          <article className={styles.rule}>
            <h3>B. Ventas opcionales y servicio mínimo global</h3>
            <Equation>0 ≤ {variable("q", "pnt")} ≤ {variable("d", "pnt", "N")} &nbsp; ∀ (p, n, t) ∈ 𝒟</Equation>
            <p>La corrida de referencia de solo contratos fija {variable("q", "pnt")} = 0.</p>
            <Equation>{sum("𝒟")} {variable("q", "pnt")} ≥ {variable("η")} {sum("𝒟")} {variable("d", "pnt", "N")} &nbsp; (si η &gt; 0)</Equation>
          </article>

          <article className={styles.rule}>
            <h3>C. Activación de producción y lote mínimo condicional (∀ p ∈ P, t ∈ T)</h3>
            <Equation>
              <span>{variable("x", "pt")} ≤ {variable("U", "pt")} {variable("y", "pt")},</span>
              <span>{variable("x", "pt")} ≥ {variable("κ")} {variable("L", "p")} {variable("y", "pt")}</span>
            </Equation>
            <p>La cota inferior aplica cuando el lote mínimo está activo. {variable("U", "pt")} es la cota superior por máquina más restrictiva en <var>M<sub>p</sub></var>.</p>
            <Equation>
              <span>{variable("U", "pt")} = min<sub>m ∈ Mₚ</sub></span>
              <span className={styles.fraction}>
                <span>max(0, {variable("R", "mt", "ef")} + {variable("O", "mt", "ef")} − {variable("τ", undefined, "leg")})</span>
                <span>{variable("a", "pm")}</span>
              </span>
            </Equation>
            <p>El numerador se mide en segundos y a<sub>pm</sub> en s/m: U<sub>pt</sub> queda en metros. La protección max(0, …) coincide con Pyomo.</p>
          </article>

          <article className={styles.rule}>
            <h3>D. Carga, cambios de formato, capacidades y ventana operativa (∀ m ∈ M, t ∈ T)</h3>
            <Equation>
              <span>{variable("r", "mt")} + {variable("o", "mt")} =</span>
              <span>{sum("p ∈ Pₘ")} {variable("a", "pm")} {variable("x", "pt")} + {variable("τ")} {variable("k", "mt")}</span>
            </Equation>
            <Equation>{variable("k", "mt")} ≥ {sum("p ∈ Pₘ")} {variable("y", "pt")} − 1 &nbsp; (modo integrado con τ &gt; 0 o F &gt; 0)</Equation>
            <Equation>
              <span>{variable("r", "mt")} ≤ {variable("R", "mt", "ef")},</span>
              <span>{variable("o", "mt")} ≤ {variable("O", "mt", "ef")},</span>
              <span>{variable("r", "mt")} + {variable("o", "mt")} ≤ min({variable("W", undefined, "ef")}, {variable("R", "mt", "ef")} + {variable("O", "mt", "ef")})</span>
            </Equation>
            <p>En búsqueda exploratoria de secuencias factibles (cuando un mes excede 210 h en el DES), se agregan cortes temporales de carga sobre el mes fallido con factores β<sub>j</sub> ∈ &#123;0.98, 0.94, 0.88, 0.78, 0.65&#125; conservando siempre la cota superior del intento base β<sub>0</sub> = 1.0.</p>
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

      <section className={shared.section} aria-labelledby="model-domains">
        <h2 id="model-domains">5. Dominio de las variables y modos de ejecución</h2>
        <Equation>
          {variable("x", "pt")}, {variable("I", "pt")} ≥ 0; &nbsp;
          {variable("q", "pnt")} ≥ 0; &nbsp;
          {variable("r", "mt")}, {variable("o", "mt")}, {variable("k", "mt")} ≥ 0; &nbsp;
          {variable("y", "pt")} ∈ &#123;0, 1&#125;
        </Equation>
        <div className={shared.tablePanel} style={{ marginTop: 12 }}>
          <table className={shared.variables} aria-label="Diferencias entre modo integrado y modo legacy">
            <thead>
              <tr>
                <th scope="col">Aspecto</th>
                <th scope="col">Modo Integrado (MILP + DES · predeterminado en UI/API)</th>
                <th scope="col">Modo Legacy (MILP agregado)</th>
              </tr>
            </thead>
            <tbody>
              <tr><th scope="row">Cambios de formato</th><td>Cota inferior continua {variable("k", "mt")} en MILP + cambios efectivos medidos en el simulador DES.</td><td>Aproximación lineal por activación ({variable("τ")} y {variable("F")} por cada {variable("y", "pt")}).</td></tr>
              <tr><th scope="row">Mantenimiento y paradas</th><td>Paradas simuladas en DES; modo correctivo no cobra programa fijo (0 USD/máq), solo reparaciones.</td><td>Factor de capacidad (1 − downtime %) y costo fijo agregado por máquina.</td></tr>
              <tr><th scope="row">Ventana mensual</th><td>Exige {variable("r", "mt")} + {variable("o", "mt")} ≤ {variable("W", undefined, "ef")} y valida finalización de lotes en DES.</td><td>Solo exige límites {variable("R", "mt", "ef")} y {variable("O", "mt", "ef")}.</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className={`${shared.section} ${styles.scope}`} aria-labelledby="model-scope">
        <h2 id="model-scope">Del plan de producción a la simulación</h2>
        <p>Repetir la capacidad del primer periodo y usar una ventana de 210 h/mes son supuestos del escenario académico, no mediciones acreditadas de capacidad instalada ni un calendario laboral observado. El setup, las tasas de parada y las reparaciones son parámetros de escenario; la penalización opcional expresa un costo o preferencia configurada y no un margen perdido demostrado.</p>
        <p>El 05 comprueba con el motor del 3D que la secuencia de cada mes termine dentro de 210 h. Guarda la secuencia con sus costos efectivos y compara el objetivo del plan con la cota superior del modelo para certificar el máximo cuando coinciden.</p>
        <nav className={shared.actions} aria-label="Análisis del plan">
          <button type="button" onClick={() => onNavigate("before-after")}><Scale size={16} aria-hidden="true" /> Antes vs. Ahora y escenarios (05B)</button>
          <button type="button" onClick={() => onNavigate("simulation")}><Play size={16} aria-hidden="true" /> Simulador 3D (09)</button>
        </nav>
      </section>
    </div>
  );
}
