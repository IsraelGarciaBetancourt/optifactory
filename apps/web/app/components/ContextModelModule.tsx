"use client";

import { useState } from "react";
import { FocusBanner } from "./FocusBanner";
import { ModuleGuide } from "./ModuleGuide";
import {
  ArrowRight,
  BookOpen,
  Calculator,
  Cpu,
  Factory,
  GitBranch,
  Layers,
  Scale,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";

type UmlTab = "classes" | "sequence" | "architecture";

export function ContextModule({ onNavigate }: { onNavigate: (id: string) => void }) {
  const [umlTab, setUmlTab] = useState<UmlTab>("classes");

  return (
    <div className="module-view">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">00 · Caso de Estudio y Arquitectura</p>
          <div className="module-title-row">
            <span><BookOpen size={23} /></span>
            <h1>Contexto de la fábrica y flujo de valor</h1>
          </div>
          <p>
            OptiFactory transforma datos operativos de una fábrica de cables eléctricos en un plan óptimo,
            explicable y comprobable frente a la situación actual sin optimización.
          </p>
        </div>
        <span className="module-status available"><span className="connection-dot" />Modelo IO + Simulación</span>
      </section>

      <ModuleGuide moduleId="context" />

      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">Del problema operativo a la predicción</p>
            <h2>¿Por qué la fábrica necesita OptiFactory?</h2>
          </div>
          <span>Enfoque docente</span>
        </div>
        <div className="pipeline-steps">
          <article className="pipeline-step">
            <b>1</b>
            <strong>Problema real en planta</strong>
            <p>
              Falta de mantenimiento genera paradas imprevistas; los cambios de formato consumen capacidad;
              la planeación reactiva provoca quiebres de stock (stockout) o exceso (overstock).
            </p>
          </article>
          <article className="pipeline-step">
            <b>2</b>
            <strong>Impacto económico</strong>
            <p>
              Las paradas elevan costos correctivos y reducen horas útiles; el stockout deja margen
              comercial sobre la mesa (costo de oportunidad) y el overstock inmoviliza capital.
            </p>
          </article>
          <article className="pipeline-step">
            <b>3</b>
            <strong>Objetivo único del modelo</strong>
            <p>
              Maximizar el margen operativo total modelado (ingresos menos costos) cumpliendo el 100 %
              de los pedidos contractuales obligatorios.
            </p>
          </article>
          <article className="pipeline-step">
            <b>4</b>
            <strong>Variables y solución</strong>
            <p>
              Decide producción por cable/mes, ventas opcionales, inventario, uso regular/extra y
              lotes mínimos bajo límites reales de 14 máquinas y 6 escenarios.
            </p>
          </article>
          <article className="pipeline-step">
            <b>5</b>
            <strong>Predicción y mejora</strong>
            <p>
              Demuestra el beneficio Antes vs. Ahora, proyecta demanda futura (Holt/SES/SMA), anticipa
              desgaste predictivo y valida robustez vía Monte Carlo.
            </p>
          </article>
        </div>
      </section>

      <section className="resource-metric-grid" aria-label="Escala del caso de referencia">
        <article>
          <span className="resource-metric-icon"><Layers size={19} /></span>
          <div>
            <small>Productos (Cables)</small>
            <strong>5 (A – E)</strong>
            <p>Cada uno con lote mínimo L_p, costo y ruta propia</p>
          </div>
        </article>
        <article>
          <span className="resource-metric-icon"><Factory size={19} /></span>
          <div>
            <small>Maquinaria y tiempos</small>
            <strong>14 equipos</strong>
            <p>32 relaciones producto-máquina · capacidad regular y extra</p>
          </div>
        </article>
        <article>
          <span className="resource-metric-icon"><TrendingUp size={19} /></span>
          <div>
            <small>Mercados y horizonte</small>
            <strong>12 meses</strong>
            <p>1 cliente contractual obligatorio + 2 mercados opcionales</p>
          </div>
        </article>
        <article>
          <span className="resource-metric-icon"><Sparkles size={19} /></span>
          <div>
            <small>Incertidumbre de demanda</small>
            <strong>6 escenarios</strong>
            <p>Probabilidades normalizadas · modelo estocástico 2 etapas</p>
          </div>
        </article>
      </section>

      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">Arquitectura de software y modelado</p>
            <h2>Diagramas UML del sistema</h2>
          </div>
          <span>3 vistas técnicas</span>
        </div>
        <p>Explora las entidades del modelo matemático, la secuencia de resolución con HiGHS y la arquitectura de módulos.</p>

        <div className="resource-tabs" role="tablist" aria-label="Vistas UML">
          <button type="button" role="tab" aria-selected={umlTab === "classes"} className={umlTab === "classes" ? "active" : ""} onClick={() => setUmlTab("classes")}>
            <GitBranch size={16} />Diagrama de Clases UML
          </button>
          <button type="button" role="tab" aria-selected={umlTab === "sequence"} className={umlTab === "sequence" ? "active" : ""} onClick={() => setUmlTab("sequence")}>
            <Cpu size={16} />Diagrama de Secuencia UML
          </button>
          <button type="button" role="tab" aria-selected={umlTab === "architecture"} className={umlTab === "architecture" ? "active" : ""} onClick={() => setUmlTab("architecture")}>
            <ShieldCheck size={16} />Arquitectura y Casos de Uso UML
          </button>
        </div>

        <div className="uml-container">
          {umlTab === "classes" && <UmlClassesSvg />}
          {umlTab === "sequence" && <UmlSequenceSvg />}
          {umlTab === "architecture" && <UmlArchitectureSvg />}
        </div>
      </section>

      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">Fuente académica y límites</p>
            <h2>Procedencia de los datos</h2>
          </div>
          <span>USD · supuesto del proyecto</span>
        </div>
        <p>
          Dataset de referencia: <strong>Flow-shop manufacturer marketing-operations data — small instance</strong>,
          Daniel Filipe Pereira (Mendeley Data, CC BY 4.0, DOI: 10.17632/ggfv832bgs.1). La moneda USD y la política
          de capacidad constante del primer período son decisiones documentadas del proyecto. Los resultados representan
          escenarios calculados del modelo, no registros contables históricos.
        </p>
        <p>
          Fuente original:{" "}
          <a href="https://data.mendeley.com/datasets/ggfv832bgs/1" target="_blank" rel="noreferrer">
            data.mendeley.com/datasets/ggfv832bgs/1
          </a>
        </p>
        <div className="optimization-rules" style={{ marginTop: 18 }}>
          <button type="button" onClick={() => onNavigate("model")}><Calculator size={15} /> Ver formulación matemática <ArrowRight size={14} /></button>
          <button type="button" onClick={() => onNavigate("optimization")}><Sparkles size={15} /> Optimizar (M05)</button>
          <button type="button" onClick={() => onNavigate("before-after")}><Scale size={15} /> Antes vs. Ahora y Estocástico (05B)</button>
          <button type="button" onClick={() => onNavigate("planning")}><Factory size={15} /> Mantenimiento y Durabilidad (M06)</button>
          <button type="button" onClick={() => onNavigate("inventory")}><TrendingUp size={15} /> Forecast, Stockout y Overstock (M07)</button>
        </div>
      </section>
    </div>
  );
}

export function ModelModule() {
  const sym = (base: string, sub?: string, sup?: string) => (
    <span className="io-var">
      <i>{base}</i>
      {sub && <sub>{sub}</sub>}
      {sup && <sup>{sup}</sup>}
    </span>
  );

  return (
    <div className="module-view">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">00 · Formulación Matemática · Investigación Operativa 1</p>
          <div className="module-title-row">
            <span><Calculator size={23} /></span>
            <h1>Modelo de Programación Lineal Entera Mixta (MILP)</h1>
          </div>
          <p>
            Formulación matemática formal de Investigación Operativa 1 ejecutada con HiGHS:
            conjuntos, parámetros, variables de decisión, función objetivo única y restricciones numeradas.
          </p>
        </div>
        <span className="module-status available"><span className="connection-dot" />Pyomo + HiGHS</span>
      </section>

      <ModuleGuide moduleId="model" />
      <FocusBanner />

      {/* 1. Conjuntos e Índices */}
      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">1 · Índices y Conjuntos</p>
            <h2>Dominio del sistema productivo</h2>
          </div>
          <span>Notación estándar IO-1</span>
        </div>
        <div className="io-sets-grid">
          <div className="io-set-chip"><span className="io-var"><i>p</i> ∈ <i>P</i></span><small>Productos / familias de cables eléctricos</small></div>
          <div className="io-set-chip"><span className="io-var"><i>m</i> ∈ <i>M</i></span><small>Máquinas o centros de trabajo disponibles</small></div>
          <div className="io-set-chip"><span className="io-var"><i>t</i> ∈ <i>T</i></span><small>Periodos mensuales de planificación (1, …, |<i>T</i>|)</small></div>
          <div className="io-set-chip"><span className="io-var"><i>n</i> ∈ <i>N</i></span><small>Mercados opcionales no contractuales</small></div>
          <div className="io-set-chip"><span className="io-var"><i>s</i> ∈ <i>S</i></span><small>Escenarios de demanda (extensión estocástica)</small></div>
          <div className="io-set-chip"><span className="io-var">(<i>p</i>, <i>m</i>) ∈ <i>A</i></span><small>Pares producto–máquina con ruta activa (<i>a</i><sub><i>pm</i></sub> &gt; 0)</small></div>
        </div>
      </section>

      {/* 2. Parámetros del Modelo */}
      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">2 · Parámetros (Datos conocidos del Excel)</p>
            <h2>Coeficientes técnicos, capacidades y costos</h2>
          </div>
          <span>Valores fijos por corrida</span>
        </div>
        <div className="resource-table" style={{ marginTop: 12 }}>
          <table>
            <thead>
              <tr>
                <th scope="col">Símbolo</th>
                <th scope="col">Descripción operativa</th>
                <th scope="col">Unidad / Fuente</th>
              </tr>
            </thead>
            <tbody>
              <tr><td>{sym("d", "pt", "C")}, {sym("π", "pt", "C")}</td><td>Demanda contractual obligatoria y precio efectivo neto (tras descuento)</td><td>Unidades · USD/u.</td></tr>
              <tr><td>{sym("d", "pnt", "N")}, {sym("π", "pnt", "N")}</td><td>Demanda opcional máxima y precio unitario en el mercado {sym("n")}</td><td>Unidades · USD/u.</td></tr>
              <tr><td>{sym("c", "p")}, {sym("L", "p")}, {sym("I", "p0")}</td><td>Costo variable de producción, lote mínimo obligatorio e inventario inicial</td><td>USD/u. · Unidades</td></tr>
              <tr><td>{sym("a", "pm")}</td><td>Tiempo unitario de procesamiento del producto {sym("p")} en máquina {sym("m")}</td><td>U. tiempo / unidad</td></tr>
              <tr><td>{sym("R", "mt")}, {sym("O", "mt")}</td><td>Capacidad disponible en horario regular y extraordinario (política periodo 1)</td><td>U. tiempo</td></tr>
              <tr><td>{sym("g", "m")}, {sym("δ", "m")}</td><td>Costo horario regular de máquina {sym("m")} y sobrecosto por hora extra</td><td>USD/u. tiempo · %</td></tr>
              <tr><td>{sym("h")}</td><td>Costo de mantener una unidad en inventario al cierre del periodo</td><td>USD / u. · periodo</td></tr>
              <tr><td>{sym("ρ")}, {sym("T", undefined, "cambio")}, {sym("F", undefined, "setup")}, {sym("C", undefined, "mant")}</td><td>Fracción de paradas, tiempo de cambio por lote, costo fijo de setup y programa de mantenimiento</td><td>% · U. tiempo · USD</td></tr>
              <tr><td>{sym("U", "pt")}</td><td>Cota superior técnica de producción mensual según disponibilidad neta de ruta</td><td>Unidades</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* 3. Variables de Decisión */}
      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">3 · Variables de Decisión</p>
            <h2>Incógnitas que determina el optimizador</h2>
          </div>
          <span>Dominio mixto entero</span>
        </div>
        <div className="resource-table" style={{ marginTop: 12 }}>
          <table>
            <thead>
              <tr>
                <th scope="col">Variable</th>
                <th scope="col">Interpretación en Investigación Operativa</th>
                <th scope="col">Naturaleza</th>
              </tr>
            </thead>
            <tbody>
              <tr><td>{sym("x", "pt")}</td><td>Unidades a fabricar del cable {sym("p")} durante el periodo {sym("t")}</td><td>Continua no negativa (≥ 0)</td></tr>
              <tr><td>{sym("I", "pt")}</td><td>Inventario final del cable {sym("p")} almacenado al cierre del periodo {sym("t")}</td><td>Continua no negativa (≥ 0)</td></tr>
              <tr><td>{sym("y", "pt")}</td><td>Variable binaria de activación de lote: vale 1 si se fabrica {sym("p")} en {sym("t")}, 0 si no</td><td>Binaria ∈ &#123;0, 1&#125;</td></tr>
              <tr><td>{sym("q", "pnt")}</td><td>Unidades de demanda opcional aceptadas para venta en el mercado {sym("n")}</td><td>Continua no negativa (≥ 0)</td></tr>
              <tr><td>{sym("r", "mt")}, {sym("o", "mt")}</td><td>Tiempo regular y extraordinario utilizado en la máquina {sym("m")} durante {sym("t")}</td><td>Continuas no negativas (≥ 0)</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* 4. Función Objetivo */}
      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">4 · Función Objetivo (Criterio Único)</p>
            <h2>Maximizar el Margen Operativo Total</h2>
          </div>
          <span>Ejecutado en M05</span>
        </div>

        <div className="io-formulation">
          <div className="io-obj-header">Maximizar el margen neto operativo (ingresos totales menos costos operativos):</div>
          <div className="io-obj-formula">
            <span className="io-obj-lhs">Max <i>Z</i> =</span>
            <span className="io-obj-terms">
              <span>∑<sub><i>p</i>∈<i>P</i>, <i>t</i>∈<i>T</i></sub> <i>π</i><sub><i>pt</i></sub><sup>C</sup> <i>d</i><sub><i>pt</i></sub><sup>C</sup></span>
              <span>+ ∑<sub><i>p</i>∈<i>P</i>, <i>n</i>∈<i>N</i>, <i>t</i>∈<i>T</i></sub> <i>π</i><sub><i>pnt</i></sub><sup>N</sup> <i>q</i><sub><i>pnt</i></sub></span>
              <span className="io-cost-term">− ∑<sub><i>p</i>∈<i>P</i>, <i>t</i>∈<i>T</i></sub> <i>c</i><sub><i>p</i></sub> <i>x</i><sub><i>pt</i></sub></span>
              <span className="io-cost-term">− ∑<sub><i>m</i>∈<i>M</i>, <i>t</i>∈<i>T</i></sub> [ <i>g</i><sub><i>m</i></sub> <i>r</i><sub><i>mt</i></sub> + <i>g</i><sub><i>m</i></sub>(1 + <i>δ</i><sub><i>m</i></sub>) <i>o</i><sub><i>mt</i></sub> ]</span>
              <span className="io-cost-term">− ∑<sub><i>p</i>∈<i>P</i>, <i>t</i>∈<i>T</i></sub> <i>h</i> <i>I</i><sub><i>pt</i></sub></span>
              <span className="io-cost-term">− ∑<sub><i>p</i>∈<i>P</i>, <i>t</i>∈<i>T</i></sub> <i>F</i><sup>setup</sup> <i>y</i><sub><i>pt</i></sub> − <i>C</i><sup>mant</sup></span>
            </span>
          </div>
          <p className="io-formulation-note">
            El término <i>C</i><sup>mant</sup> es una constante contable del programa elegido (no altera la selección óptima por sí sola);
            el impacto operativo real del mantenimiento actúa aumentando la capacidad neta (1 − <i>ρ</i>) disponible en planta.
          </p>
        </div>

        <article className="math-card" style={{ marginTop: 14 }}>
          <span className="delta-pill positive">Criterio académico de IO-1</span>
          <h3 style={{ marginTop: 8 }}>¿Por qué maximizar margen y no minimizar costos?</h3>
          <p>
            Al existir demanda opcional <i>q</i><sub><i>pnt</i></sub> con precio propio <i>π</i><sub><i>pnt</i></sub><sup>N</sup> por mercado y periodo,
            el ingreso comercial depende de las decisiones del modelo (ingreso variable). Si se minimizara únicamente el costo total,
            el optimizador fijaría <i>q</i><sub><i>pnt</i></sub> = 0 y rechazaría pedidos altamente rentables.
          </p>
          <p style={{ marginTop: 8 }}>
            <strong>Caso equivalente ya incluido:</strong> cuando el ingreso es fijo (sin ventas opcionales), minimizar costos equivale exactamente a
            maximizar margen; ese caso corresponde al botón <strong>“Referencia solo contratos”</strong> del Módulo 05.
          </p>
        </article>
      </section>

      {/* 5. Restricciones Numeradas */}
      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">5 · Restricciones del Modelo (Sujeto a:)</p>
            <h2>Ecuaciones e inecuaciones de factibilidad física y comercial</h2>
          </div>
          <span>7 grupos de restricciones</span>
        </div>

        <div className="io-eq-list">
          <div className="io-eq-row">
            <div className="io-eq-body">
              <div className="io-eq-title">Balance de inventario (conservación de flujo)</div>
              <div className="io-eq-math">
                <i>I</i><sub><i>p</i>,<i>t</i>−1</sub> + <i>x</i><sub><i>pt</i></sub> − <i>I</i><sub><i>pt</i></sub> − ∑<sub><i>n</i>∈<i>N</i></sub> <i>q</i><sub><i>pnt</i></sub> = <i>d</i><sub><i>pt</i></sub><sup>C</sup>
              </div>
            </div>
            <div className="io-eq-meta">
              <span className="io-eq-forall">∀ <i>p</i> ∈ <i>P</i>, ∀ <i>t</i> ∈ <i>T</i> &nbsp;(con <i>I</i><sub><i>p</i>,0</sub> = <i>I</i><sub><i>p</i>0</sub>)</span>
              <span className="io-eq-num">(1)</span>
            </div>
          </div>

          <div className="io-eq-row">
            <div className="io-eq-body">
              <div className="io-eq-title">Cota superior de demanda opcional</div>
              <div className="io-eq-math">
                <i>q</i><sub><i>pnt</i></sub> ≤ <i>d</i><sub><i>pnt</i></sub><sup>N</sup>
              </div>
            </div>
            <div className="io-eq-meta">
              <span className="io-eq-forall">∀ <i>p</i> ∈ <i>P</i>, ∀ <i>n</i> ∈ <i>N</i>, ∀ <i>t</i> ∈ <i>T</i></span>
              <span className="io-eq-num">(2)</span>
            </div>
          </div>

          <div className="io-eq-row">
            <div className="io-eq-body">
              <div className="io-eq-title">Cantidad mínima de producción (lote mínimo)</div>
              <div className="io-eq-math">
                <i>x</i><sub><i>pt</i></sub> ≥ <i>L</i><sub><i>p</i></sub> · <i>y</i><sub><i>pt</i></sub>
              </div>
            </div>
            <div className="io-eq-meta">
              <span className="io-eq-forall">∀ <i>p</i> ∈ <i>P</i>, ∀ <i>t</i> ∈ <i>T</i></span>
              <span className="io-eq-num">(3)</span>
            </div>
          </div>

          <div className="io-eq-row">
            <div className="io-eq-body">
              <div className="io-eq-title">Activación de producción y cota máxima en ruta</div>
              <div className="io-eq-math">
                <i>x</i><sub><i>pt</i></sub> ≤ <i>U</i><sub><i>pt</i></sub> · <i>y</i><sub><i>pt</i></sub>
              </div>
            </div>
            <div className="io-eq-meta">
              <span className="io-eq-forall">∀ <i>p</i> ∈ <i>P</i>, ∀ <i>t</i> ∈ <i>T</i></span>
              <span className="io-eq-num">(4)</span>
            </div>
          </div>

          <div className="io-eq-row">
            <div className="io-eq-body">
              <div className="io-eq-title">Balance de carga en máquina (proceso + tiempo de cambio)</div>
              <div className="io-eq-math">
                ∑<sub><i>p</i>:(<i>p</i>,<i>m</i>)∈<i>A</i></sub> (<i>a</i><sub><i>pm</i></sub> <i>x</i><sub><i>pt</i></sub> + <i>T</i><sup>cambio</sup> <i>y</i><sub><i>pt</i></sub>) = <i>r</i><sub><i>mt</i></sub> + <i>o</i><sub><i>mt</i></sub>
              </div>
            </div>
            <div className="io-eq-meta">
              <span className="io-eq-forall">∀ <i>m</i> ∈ <i>M</i>, ∀ <i>t</i> ∈ <i>T</i></span>
              <span className="io-eq-num">(5)</span>
            </div>
          </div>

          <div className="io-eq-row">
            <div className="io-eq-body">
              <div className="io-eq-title">Disponibilidad neta de tiempo regular y extraordinario</div>
              <div className="io-eq-math">
                <i>r</i><sub><i>mt</i></sub> ≤ (1 − <i>ρ</i>) <i>R</i><sub><i>mt</i></sub> , &nbsp;&nbsp; <i>o</i><sub><i>mt</i></sub> ≤ (1 − <i>ρ</i>) <i>O</i><sub><i>mt</i></sub>
              </div>
            </div>
            <div className="io-eq-meta">
              <span className="io-eq-forall">∀ <i>m</i> ∈ <i>M</i>, ∀ <i>t</i> ∈ <i>T</i></span>
              <span className="io-eq-num">(6)</span>
            </div>
          </div>

          <div className="io-eq-row">
            <div className="io-eq-body">
              <div className="io-eq-title">No negatividad e integralidad</div>
              <div className="io-eq-math">
                <i>x</i><sub><i>pt</i></sub>, <i>I</i><sub><i>pt</i></sub>, <i>q</i><sub><i>pnt</i></sub>, <i>r</i><sub><i>mt</i></sub>, <i>o</i><sub><i>mt</i></sub> ≥ 0 ; &nbsp;&nbsp; <i>y</i><sub><i>pt</i></sub> ∈ &#123;0, 1&#125;
              </div>
            </div>
            <div className="io-eq-meta">
              <span className="io-eq-forall">∀ <i>p</i>, <i>n</i>, <i>m</i>, <i>t</i></span>
              <span className="io-eq-num">(7)</span>
            </div>
          </div>
        </div>
      </section>

      {/* 6. Extensión Estocástica y Puente Antes vs. Ahora */}
      <section className="optimization-panel">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">6 · Extensión Estocástica y Puente Antes vs. Ahora (Módulo 05B)</p>
            <h2>Decisión bajo incertidumbre (2 etapas) y descomposición de valor</h2>
          </div>
          <span>6 escenarios</span>
        </div>

        <div className="math-grid">
          <article className="math-card">
            <span className="delta-pill positive">Programación Estocástica de 2 Etapas</span>
            <h3 style={{ marginTop: 8 }}>Valor de la información e incertidumbre</h3>
            <div className="io-eq-list" style={{ marginTop: 10 }}>
              <div className="io-eq-row">
                <div className="io-eq-body">
                  <div className="io-eq-title">Etapa 1 (Aquí y Ahora)</div>
                  <div className="io-eq-math"><i>x</i><sub><i>pt</i></sub>, <i>y</i><sub><i>pt</i></sub>, <i>r</i><sub><i>mt</i></sub>, <i>o</i><sub><i>mt</i></sub> únicas ∀ <i>s</i> ∈ <i>S</i></div>
                </div>
                <span className="io-eq-num">(E1)</span>
              </div>
              <div className="io-eq-row">
                <div className="io-eq-body">
                  <div className="io-eq-title">Etapa 2 (Recurso con prob. <i>p</i><sub><i>s</i></sub>)</div>
                  <div className="io-eq-math"><i>q</i><sub><i>pnts</i></sub>, <i>I</i><sub><i>pts</i></sub>, <i>w</i><sub><i>pts</i></sub> ajustadas por escenario</div>
                </div>
                <span className="io-eq-num">(E2)</span>
              </div>
              <div className="io-eq-row">
                <div className="io-eq-body">
                  <div className="io-eq-title">Indicadores clásicos EVPI y VSS</div>
                  <div className="io-eq-math">EVPI = <i>WS</i> − <i>RP</i> ≥ 0 , &nbsp; VSS = <i>RP</i> − <i>EEV</i> ≥ 0</div>
                </div>
                <span className="io-eq-num">(E3)</span>
              </div>
            </div>
            <p style={{ marginTop: 10 }}>
              Complementado con criterios clásicos (Bayes, Laplace, Wald Maximin, Maximax, Hurwicz <i>α</i> y Savage Minimax Regret) y simulación Monte Carlo.
            </p>
          </article>

          <article className="math-card">
            <span className="delta-pill positive">Puente Antes vs. Ahora (A → B → C → D)</span>
            <h3 style={{ marginTop: 8 }}>Aislamiento causal del beneficio</h3>
            <div className="io-eq-list" style={{ marginTop: 10 }}>
              <div className="io-eq-row">
                <div className="io-eq-body">
                  <div className="io-eq-title">A · Antes (Práctica actual)</div>
                  <div className="io-eq-math">Heurística reactiva · <i>ρ</i> = 12 % · <i>T</i><sup>cambio</sup> = 14 400</div>
                </div>
                <span className="io-eq-num">A</span>
              </div>
              <div className="io-eq-row">
                <div className="io-eq-body">
                  <div className="io-eq-title">B · + Optimización MILP</div>
                  <div className="io-eq-math">MILP óptimo bajo condiciones de A (Δ<sub>1</sub> = <i>B</i> − <i>A</i>)</div>
                </div>
                <span className="io-eq-num">B</span>
              </div>
              <div className="io-eq-row">
                <div className="io-eq-body">
                  <div className="io-eq-title">C · + Mantenimiento predictivo</div>
                  <div className="io-eq-math">MILP con <i>ρ</i> = 1.5 % (Δ<sub>2</sub> = <i>C</i> − <i>B</i>)</div>
                </div>
                <span className="io-eq-num">C</span>
              </div>
              <div className="io-eq-row">
                <div className="io-eq-body">
                  <div className="io-eq-title">D · Ahora (OptiFactory + SMED)</div>
                  <div className="io-eq-math">MILP predictivo · <i>T</i><sup>cambio</sup> = 7 200 (Δ<sub>3</sub> = <i>D</i> − <i>C</i>)</div>
                </div>
                <span className="io-eq-num">D</span>
              </div>
            </div>
          </article>
        </div>
      </section>
    </div>
  );
}

function UmlClassesSvg() {
  return (
    <svg viewBox="0 0 980 430" className="uml-svg" role="img" aria-label="Diagrama de Clases UML de OptiFactory">
      <defs>
        <marker id="arrow" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
          <polygon points="0 0, 10 3.5, 0 7" fill="#335c94" />
        </marker>
      </defs>
      {/* Box 1: Dataset */}
      <rect x="20" y="25" width="215" height="150" rx="10" fill="#f8fbff" stroke="#2563eb" strokeWidth="1.8" />
      <rect x="20" y="25" width="215" height="34" rx="10" fill="#1e3a8a" />
      <text x="127" y="47" textAnchor="middle" fill="#ffffff" fontSize="13" fontWeight="700">Dataset (Dominio Excel)</text>
      <text x="34" y="78" fill="#1e293b" fontSize="11">+ products: Product[5]</text>
      <text x="34" y="96" fill="#1e293b" fontSize="11">+ machines: Machine[14]</text>
      <text x="34" y="114" fill="#1e293b" fontSize="11">+ scenarios: Scenario[6]</text>
      <text x="34" y="132" fill="#1e293b" fontSize="11">+ contracts: ContractTerm[]</text>
      <text x="34" y="150" fill="#1e293b" fontSize="11">+ initial_end_stock, holding_cost</text>
      <text x="34" y="166" fill="#0f766e" fontSize="10.5" fontWeight="600">validateContract_v1()</text>

      {/* Box 2: OptimizationRun */}
      <rect x="310" y="20" width="265" height="175" rx="10" fill="#f8fbff" stroke="#0f62fe" strokeWidth="1.8" />
      <rect x="310" y="20" width="265" height="34" rx="10" fill="#0f62fe" />
      <text x="442" y="42" textAnchor="middle" fill="#ffffff" fontSize="13" fontWeight="700">OptimizationRun (MILP HiGHS)</text>
      <text x="324" y="74" fill="#1e293b" fontSize="11">+ objective: max margen</text>
      <text x="324" y="92" fill="#1e293b" fontSize="11">+ enforce_min_lot, min_lot_mult</text>
      <text x="324" y="110" fill="#1e293b" fontSize="11">+ maintenance_mode, downtime_pct</text>
      <text x="324" y="128" fill="#1e293b" fontSize="11">+ changeover_time, setup_cost</text>
      <text x="324" y="146" fill="#1e293b" fontSize="11">+ objective_value, result_summary</text>
      <line x1="310" y1="156" x2="575" y2="156" stroke="#cbd5e1" />
      <text x="324" y="174" fill="#0f62fe" fontSize="11" fontWeight="600">+ execute_optimization_run()</text>
      <text x="324" y="189" fill="#0f62fe" fontSize="11" fontWeight="600">+ create_parameter_experiment()</text>

      {/* Box 3: BeforeAfter & Stochastic */}
      <rect x="650" y="20" width="305" height="175" rx="10" fill="#f5fbfa" stroke="#0d9488" strokeWidth="1.8" />
      <rect x="650" y="20" width="305" height="34" rx="10" fill="#0d9488" />
      <text x="802" y="42" textAnchor="middle" fill="#ffffff" fontSize="13" fontWeight="700">BeforeAfter &amp; StochasticService</text>
      <text x="664" y="74" fill="#1e293b" fontSize="11">+ present_vs_optimized: DeltaKPIs</text>
      <text x="664" y="92" fill="#1e293b" fontSize="11">+ ws, rp, eev, evpi, vss</text>
      <text x="664" y="110" fill="#1e293b" fontSize="11">+ decision_matrix: 6 Criterios IO</text>
      <text x="664" y="128" fill="#1e293b" fontSize="11">+ monte_carlo: VaR_P5, CVaR_5</text>
      <line x1="650" y1="142" x2="955" y2="142" stroke="#cbd5e1" />
      <text x="664" y="162" fill="#0f766e" fontSize="11" fontWeight="600">+ build_before_after_comparison()</text>
      <text x="664" y="180" fill="#0f766e" fontSize="11" fontWeight="600">+ build_stochastic_analysis()</text>

      {/* Box 4: InventoryAnalytics */}
      <rect x="20" y="250" width="290" height="155" rx="10" fill="#f8fbff" stroke="#4f46e5" strokeWidth="1.8" />
      <rect x="20" y="250" width="290" height="34" rx="10" fill="#4f46e5" />
      <text x="165" y="272" textAnchor="middle" fill="#ffffff" fontSize="13" fontWeight="700">InventoryAnalyticsService</text>
      <text x="34" y="304" fill="#1e293b" fontSize="11">+ forecast: Holt | SES | SMA | Expected</text>
      <text x="34" y="322" fill="#1e293b" fontSize="11">+ accuracy: MAE, RMSE, MAPE, Bias</text>
      <text x="34" y="340" fill="#1e293b" fontSize="11">+ stockout: unmet, opportunity_cost</text>
      <text x="34" y="358" fill="#1e293b" fontSize="11">+ overstock: capital, excess_holding</text>
      <line x1="20" y1="370" x2="310" y2="370" stroke="#cbd5e1" />
      <text x="34" y="390" fill="#4338ca" fontSize="11" fontWeight="600">+ build_inventory_analytics()</text>

      {/* Box 5: MaintenanceAnalysis */}
      <rect x="345" y="250" width="295" height="155" rx="10" fill="#f8fbff" stroke="#d97706" strokeWidth="1.8" />
      <rect x="345" y="250" width="295" height="34" rx="10" fill="#b45309" />
      <text x="492" y="272" textAnchor="middle" fill="#ffffff" fontSize="13" fontWeight="700">Maintenance &amp; DurabilityService</text>
      <text x="359" y="304" fill="#1e293b" fontSize="11">+ strategies: Corrective | Prev | Pred</text>
      <text x="359" y="322" fill="#1e293b" fontSize="11">+ with_vs_without: net_savings, roi</text>
      <text x="359" y="340" fill="#1e293b" fontSize="11">+ durability_pct, weibull_reliability</text>
      <text x="359" y="358" fill="#1e293b" fontSize="11">+ changeovers, risk_score, 8_vars</text>
      <line x1="345" y1="370" x2="640" y2="370" stroke="#cbd5e1" />
      <text x="359" y="390" fill="#b45309" fontSize="11" fontWeight="600">+ build_maintenance_analysis()</text>

      {/* Box 6: FactorySimulation */}
      <rect x="675" y="250" width="280" height="155" rx="10" fill="#f8fbff" stroke="#0c1829" strokeWidth="1.8" />
      <rect x="675" y="250" width="280" height="34" rx="10" fill="#0c1829" />
      <text x="815" y="272" textAnchor="middle" fill="#ffffff" fontSize="13" fontWeight="700">FactorySimulation (3D DES)</text>
      <text x="689" y="304" fill="#1e293b" fontSize="11">+ changeoverTime, maintenanceProfile</text>
      <text x="689" y="322" fill="#1e293b" fontSize="11">+ lots, queues, breakdowns, durability</text>
      <text x="689" y="340" fill="#1e293b" fontSize="11">+ snapshot(): MachineState[14]</text>
      <line x1="675" y1="354" x2="955" y2="354" stroke="#cbd5e1" />
      <text x="689" y="375" fill="#0f172a" fontSize="11" fontWeight="600">+ advance(delta)</text>
      <text x="689" y="393" fill="#0f172a" fontSize="11" fontWeight="600">+ comparePresentVsOptimized()</text>

      {/* Connectors */}
      <line x1="235" y1="98" x2="306" y2="98" stroke="#335c94" strokeWidth="1.8" markerEnd="url(#arrow)" />
      <line x1="575" y1="98" x2="646" y2="98" stroke="#335c94" strokeWidth="1.8" markerEnd="url(#arrow)" />
      <line x1="370" y1="195" x2="210" y2="246" stroke="#335c94" strokeWidth="1.6" markerEnd="url(#arrow)" />
      <line x1="455" y1="195" x2="480" y2="246" stroke="#335c94" strokeWidth="1.6" markerEnd="url(#arrow)" />
      <line x1="540" y1="195" x2="755" y2="246" stroke="#335c94" strokeWidth="1.6" markerEnd="url(#arrow)" />
    </svg>
  );
}

function UmlSequenceSvg() {
  return (
    <svg viewBox="0 0 980 390" className="uml-svg" role="img" aria-label="Diagrama de Secuencia UML">
      <defs>
        <marker id="seqArrow" markerWidth="9" markerHeight="7" refX="8" refY="3.5" orient="auto">
          <polygon points="0 0, 9 3.5, 0 7" fill="#0f62fe" />
        </marker>
        <marker id="retArrow" markerWidth="9" markerHeight="7" refX="8" refY="3.5" orient="auto">
          <polygon points="0 0, 9 3.5, 0 7" fill="#0d9488" />
        </marker>
      </defs>
      {/* Lifelines */}
      {[
        { x: 95, label: "Usuario / Gerencia", color: "#0c1829" },
        { x: 285, label: "Next.js Liquid Glass", color: "#0f62fe" },
        { x: 485, label: "FastAPI + JWT", color: "#1d4ed8" },
        { x: 690, label: "Celery + HiGHS MILP", color: "#0d9488" },
        { x: 885, label: "Analytics & 3D DES", color: "#4f46e5" },
      ].map((actor) => (
        <g key={actor.label}>
          <rect x={actor.x - 78} y="16" width="156" height="36" rx="8" fill={actor.color} />
          <text x={actor.x} y="39" textAnchor="middle" fill="#ffffff" fontSize="11.5" fontWeight="700">{actor.label}</text>
          <line x1={actor.x} y1="52" x2={actor.x} y2="365" stroke="#94a3b8" strokeDasharray="5 4" strokeWidth="1.5" />
        </g>
      ))}
      {/* Sequence Messages */}
      <line x1="95" y1="88" x2="281" y2="88" stroke="#0f62fe" strokeWidth="1.8" markerEnd="url(#seqArrow)" />
      <text x="188" y="81" textAnchor="middle" fill="#0f172a" fontSize="11">1. Elige escenario, objetivo y opciones</text>

      <line x1="285" y1="126" x2="481" y2="126" stroke="#0f62fe" strokeWidth="1.8" markerEnd="url(#seqArrow)" />
      <text x="383" y="119" textAnchor="middle" fill="#0f172a" fontSize="11">2. POST /production-optimization/runs</text>

      <line x1="485" y1="164" x2="686" y2="164" stroke="#0f62fe" strokeWidth="1.8" markerEnd="url(#seqArrow)" />
      <text x="585" y="157" textAnchor="middle" fill="#0f172a" fontSize="11">3. Construye Pyomo y resuelve HiGHS</text>

      <line x1="690" y1="204" x2="489" y2="204" stroke="#0d9488" strokeWidth="1.8" strokeDasharray="4 3" markerEnd="url(#retArrow)" />
      <text x="589" y="197" textAnchor="middle" fill="#0f766e" fontSize="11">4. Persiste solución óptima verificada</text>

      <line x1="285" y1="246" x2="881" y2="246" stroke="#0f62fe" strokeWidth="1.8" markerEnd="url(#seqArrow)" />
      <text x="583" y="239" textAnchor="middle" fill="#0f172a" fontSize="11">5. Solicita Antes vs. Ahora, Estocástico, Forecast y Mantenimiento</text>

      <line x1="885" y1="290" x2="289" y2="290" stroke="#0d9488" strokeWidth="1.8" strokeDasharray="4 3" markerEnd="url(#retArrow)" />
      <text x="587" y="283" textAnchor="middle" fill="#0f766e" fontSize="11">6. Devuelve Δ Margen, EVPI/VSS, Stockout/Overstock, Durabilidad</text>

      <line x1="285" y1="334" x2="99" y2="334" stroke="#0d9488" strokeWidth="1.8" strokeDasharray="4 3" markerEnd="url(#retArrow)" />
      <text x="192" y="327" textAnchor="middle" fill="#0f766e" fontSize="11">7. Visualiza valor comercial y flujo 3D</text>
    </svg>
  );
}

function UmlArchitectureSvg() {
  return (
    <svg viewBox="0 0 980 390" className="uml-svg" role="img" aria-label="Diagrama de Arquitectura y Casos de Uso UML">
      <rect x="210" y="18" width="540" height="352" rx="16" fill="#f8fbff" stroke="#3b82f6" strokeWidth="2" />
      <text x="480" y="44" textAnchor="middle" fill="#1e3a8a" fontSize="14" fontWeight="700">Sistema OptiFactory (Casos de Uso y Servicios)</text>

      {/* Actors */}
      <circle cx="85" cy="110" r="20" fill="#dbeafe" stroke="#1d4ed8" strokeWidth="2" />
      <line x1="85" y1="130" x2="85" y2="180" stroke="#1d4ed8" strokeWidth="2" />
      <line x1="55" y1="150" x2="115" y2="150" stroke="#1d4ed8" strokeWidth="2" />
      <text x="85" y="202" textAnchor="middle" fill="#0f172a" fontSize="12" fontWeight="700">Administrador / Analista</text>

      <circle cx="85" cy="270" r="20" fill="#ccfbf1" stroke="#0d9488" strokeWidth="2" />
      <line x1="85" y1="290" x2="85" y2="338" stroke="#0d9488" strokeWidth="2" />
      <line x1="55" y1="308" x2="115" y2="308" stroke="#0d9488" strokeWidth="2" />
      <text x="85" y="360" textAnchor="middle" fill="#0f172a" fontSize="12" fontWeight="700">Gerencia / Jurado (Viewer)</text>

      {/* Use Case Ovals */}
      {[
        { cx: 350, cy: 96, title: "UC1: Validar e Importar Excel", sub: "ETL 23 tablas · M01", stroke: "#2563eb" },
        { cx: 610, cy: 96, title: "UC2: Optimizar MILP (Max Margen)", sub: "Lote min · Mantenimiento · M05", stroke: "#0f62fe" },
        { cx: 350, cy: 178, title: "UC3: Simular Antes vs. Ahora", sub: "Beneficio de venta · M05B", stroke: "#0d9488" },
        { cx: 610, cy: 178, title: "UC4: Decisión Estocástica", sub: "EVPI · VSS · Monte Carlo · M05B", stroke: "#0d9488" },
        { cx: 350, cy: 260, title: "UC5: Mantenimiento y Cambio", sub: "Predictivo · Durabilidad · M06", stroke: "#d97706" },
        { cx: 610, cy: 260, title: "UC6: Forecast y Stockout/Overstock", sub: "Holt/SES/SMA · Oportunidad · M07", stroke: "#4f46e5" },
        { cx: 480, cy: 332, title: "UC7: Simulador 3D y Reportes PDF/XLSX", sub: "Eventos discretos · M09 & M10", stroke: "#0c1829" },
      ].map((uc) => (
        <g key={uc.title}>
          <rect x={uc.cx - 122} y={uc.cy - 26} width="244" height="52" rx="26" fill="#ffffff" stroke={uc.stroke} strokeWidth="1.8" />
          <text x={uc.cx} y={uc.cy - 3} textAnchor="middle" fill="#0f172a" fontSize="11.5" fontWeight="700">{uc.title}</text>
          <text x={uc.cx} y={uc.cy + 14} textAnchor="middle" fill="#475569" fontSize="10">{uc.sub}</text>
        </g>
      ))}

      {/* Infrastructure Column */}
      <rect x="780" y="55" width="180" height="295" rx="12" fill="#0c1829" />
      <text x="870" y="84" textAnchor="middle" fill="#7dd3fc" fontSize="12.5" fontWeight="700">Infraestructura</text>
      {[
        { y: 112, t: "PostgreSQL 16", s: "Versionado & runs" },
        { y: 168, t: "Redis + Celery", s: "Cola asíncrona" },
        { y: 224, t: "Pyomo + HiGHS", s: "Solver MILP/LP" },
        { y: 280, t: "Three.js / R3F", s: "Escena 3D planta" },
      ].map((inf) => (
        <g key={inf.t}>
          <rect x="796" y={inf.y} width="148" height="44" rx="8" fill="#1e293b" stroke="#334155" />
          <text x="870" y={inf.y + 19} textAnchor="middle" fill="#ffffff" fontSize="11.5" fontWeight="700">{inf.t}</text>
          <text x="870" y={inf.y + 34} textAnchor="middle" fill="#94a3b8" fontSize="10">{inf.s}</text>
        </g>
      ))}

      {/* Connections */}
      <line x1="115" y1="145" x2="228" y2="96" stroke="#64748b" strokeWidth="1.3" />
      <line x1="115" y1="145" x2="228" y2="178" stroke="#64748b" strokeWidth="1.3" />
      <line x1="115" y1="305" x2="228" y2="260" stroke="#64748b" strokeWidth="1.3" />
      <line x1="115" y1="305" x2="358" y2="332" stroke="#64748b" strokeWidth="1.3" />
      <line x1="750" y1="178" x2="780" y2="178" stroke="#3b82f6" strokeWidth="1.8" />
    </svg>
  );
}
