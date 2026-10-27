"use client";

import { useState } from "react";
import { Cable, ChevronRight, Menu, Settings2, X } from "lucide-react";

import { EtlModule } from "./components/EtlModule";
import { DemandSalesModule } from "./components/DemandSalesModule";
import { EconomicAnalysisModule } from "./components/EconomicAnalysisModule";
import { ModulePlaceholder } from "./components/ModulePlaceholder";
import { MachineryPlanningModule } from "./components/MachineryPlanningModule";
import { InventoryModule } from "./components/InventoryModule";
import { ProductsMachineryModule } from "./components/ProductsMachineryModule";
import { ProductionOptimizationModule } from "./components/ProductionOptimizationModule";
import { modules } from "./lib/modules";

export default function Home() {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [activeModule, setActiveModule] = useState("etl");
  const active = modules.find((module) => module.id === activeModule) ?? modules[0];

  const selectModule = (id: string) => {
    setActiveModule(id);
    setIsMenuOpen(false);
  };

  return <main className="app-shell">
    <button className={`backdrop ${isMenuOpen ? "is-visible" : ""}`} aria-label="Cerrar menú" onClick={() => setIsMenuOpen(false)} />

    <aside className={`sidebar ${isMenuOpen ? "is-open" : ""}`} aria-label="Módulos del sistema">
      <div className="brand-row">
        <div className="brand-mark"><Cable size={22} strokeWidth={2.4} /></div>
        <div><strong>OptiFactory</strong><span>Control de producción</span></div>
        <button className="icon-button sidebar-close" onClick={() => setIsMenuOpen(false)} aria-label="Cerrar menú"><X size={20} /></button>
      </div>
      <nav className="module-nav">
        <p className="nav-label">Módulos del sistema</p>
        {modules.map((module) => {
          const Icon = module.icon;
          return <button className={`module-link ${activeModule === module.id ? "active" : ""}`} key={module.id} onClick={() => selectModule(module.id)}><span className="module-number">{module.number}</span><Icon size={18} /><span>{module.name}</span></button>;
        })}
      </nav>
      <div className="sidebar-footer"><span className="connection-dot" />Servicios locales activos</div>
    </aside>

    <section className="workspace">
      <header className="topbar">
        <button className="icon-button menu-trigger" onClick={() => setIsMenuOpen(true)} aria-label="Abrir menú"><Menu size={23} /></button>
        <div className="breadcrumb"><span>OptiFactory</span><ChevronRight size={15} /><strong>{active.short}</strong></div>
        <div className="topbar-actions"><span className="environment"><span className="connection-dot" />Local</span><button className="icon-button" aria-label="Configuración"><Settings2 size={20} /></button></div>
      </header>

      <div className="dashboard-content">
        {active.id === "etl" ? <EtlModule /> : active.id === "products" ? <ProductsMachineryModule /> : active.id === "demand" ? <DemandSalesModule /> : active.id === "costs" ? <EconomicAnalysisModule /> : active.id === "optimization" ? <ProductionOptimizationModule /> : active.id === "planning" ? <MachineryPlanningModule /> : active.id === "inventory" ? <InventoryModule /> : <ModulePlaceholder module={active} />}
      </div>
    </section>
  </main>;
}
