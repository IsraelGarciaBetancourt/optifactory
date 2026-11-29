import { Settings2 } from "lucide-react";
import { projectUnits, quantityLabels, timeLabels } from "../lib/project-units";

export function SettingsModule() {
  return (
    <div className="module-view">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">Proyecto</p>
          <div className="module-title-row">
            <span><Settings2 size={23} aria-hidden="true" /></span>
            <h1>Configuración de unidades</h1>
          </div>
        </div>
      </section>
      <section className="optimization-panel" aria-labelledby="project-units-heading">
        <h2 id="project-units-heading">Unidades del proyecto</h2>
        <dl className="scenario-inputs project-unit-values">
          <div><dt>Moneda</dt><dd>Dólar estadounidense ({projectUnits.currency})</dd></div>
          <div><dt>Demanda, producción, ventas e inventario</dt><dd>{quantityLabels[projectUnits.quantity_unit]} (m)</dd></div>
          <div><dt>Tiempo de proceso y capacidad</dt><dd>{timeLabels[projectUnits.time_unit]} (s)</dd></div>
        </dl>
        <p>El plan abarca 12 meses en el caso de referencia. El simulador 3D muestra en horas la duración y la ventana operativa del mes seleccionado.</p>
      </section>
    </div>
  );
}
