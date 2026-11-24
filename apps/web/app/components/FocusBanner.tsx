"use client";

import { Target } from "lucide-react";

export function FocusBanner() {
  return (
    <section className="focus-banner" role="note" aria-label="Enfoque único del modelo">
      <Target size={16} />
      <p>
        <strong>Objetivo único del modelo:</strong> maximizar el margen operativo cumpliendo el 100 % de los contratos.
        El mantenimiento y los tiempos de cambio reducen la capacidad; el inventario y el forecast muestran las consecuencias
        (stockout / overstock).
      </p>
    </section>
  );
}
