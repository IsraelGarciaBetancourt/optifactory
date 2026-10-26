import { ArrowRight, Database, LockKeyhole } from "lucide-react";

import type { ModuleDefinition } from "../lib/modules";

export function ModulePlaceholder({ module }: { module: ModuleDefinition }) {
  const Icon = module.icon;

  return <div className="module-view placeholder-view">
    <section className="module-hero">
      <div className="module-hero-copy"><p className="eyebrow">Módulo {module.number}</p><div className="module-title-row"><span><Icon size={23} /></span><h1>{module.name}</h1></div><p>{module.description}</p></div>
      <span className="module-status planned">Planificado</span>
    </section>

    <section className="placeholder-panel">
      <div className="placeholder-icon"><LockKeyhole size={28} /></div>
      <p className="eyebrow">Espacio independiente</p>
      <h2>Este módulo se implementará en su propia pantalla</h2>
      <p>La navegación ya está separada del ETL. Cuando se desarrolle este módulo, aquí aparecerán únicamente sus operaciones, indicadores y resultados.</p>
      <div className="placeholder-data"><Database size={17} /><span><small>Datos requeridos</small><strong>{module.dataSource}</strong></span></div>
      <div className="placeholder-next"><span>Siguiente etapa del proyecto</span><ArrowRight size={17} /></div>
    </section>
  </div>;
}
