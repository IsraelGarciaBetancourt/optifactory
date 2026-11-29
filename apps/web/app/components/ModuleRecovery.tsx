"use client";

import { createContext, useContext } from "react";

export const ModuleNavigationContext = createContext<(id: string) => void>(() => {});

export function ModuleRecovery({ needsPlan = false }: { needsPlan?: boolean }) {
  const navigate = useContext(ModuleNavigationContext);
  return <div className="module-recovery"><button type="button" onClick={() => navigate("etl")}>Revisar el archivo activo</button>{needsPlan && <button type="button" onClick={() => navigate("optimization")}>Ir a calcular un plan</button>}</div>;
}
