"use client";

import { createContext, useContext } from "react";
import { ArrowRight, BookOpen, Compass } from "lucide-react";
import { moduleGuidance } from "../lib/module-guidance";

export const ModuleNavigationContext = createContext<(id: string) => void>(() => {});
export function ModuleGuide({ moduleId }: { moduleId: string }) {
  const navigate = useContext(ModuleNavigationContext);
  const guide = moduleGuidance[moduleId];
  if (!guide) return null;
  return <section className="module-guide">
    <div className="module-guide-heading"><Compass size={20} aria-hidden="true" /><h2>{guide.goal}</h2></div>
    <ol className="module-guide-steps">{guide.steps.map((step, index) => <li key={step}><span aria-hidden="true">{index + 1}</span><p>{step}</p></li>)}</ol>
    <div className="module-guide-reading"><strong>Cómo interpretar esta pantalla</strong><p>{guide.reading}</p></div>
    <div className="module-guide-bottom"><details><summary><BookOpen size={16} aria-hidden="true" />Palabras útiles</summary><dl>{guide.terms.map(([term, meaning]) => <div key={term}><dt>{term}</dt><dd>{meaning}</dd></div>)}</dl></details><button type="button" onClick={() => navigate(guide.next)}>{guide.nextLabel}<ArrowRight size={16} aria-hidden="true" /></button></div>
  </section>;
}

export function ModuleRecovery({ needsPlan = false }: { needsPlan?: boolean }) {
  const navigate = useContext(ModuleNavigationContext);
  return <div className="module-recovery"><button type="button" onClick={() => navigate("etl")}>Revisar el archivo activo</button>{needsPlan && <button type="button" onClick={() => navigate("optimization")}>Ir a calcular un plan</button>}</div>;
}
