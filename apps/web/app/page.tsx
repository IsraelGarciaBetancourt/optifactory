"use client";

import { useEffect, useState } from "react";
import { authenticatedFetch } from "./lib/api";
import { timeLabels, quantityLabels, type ProjectUnits } from "./lib/project-units";
import { SettingsModule } from "./components/SettingsModule";
import { Cable, ChevronRight, Menu, Settings2, X, LogOut, Loader2 } from "lucide-react";

import { ContextModule, ModelModule } from "./components/ContextModelModule";
import { EtlModule } from "./components/EtlModule";
import { DemandSalesModule } from "./components/DemandSalesModule";
import { EconomicAnalysisModule } from "./components/EconomicAnalysisModule";
import { ModulePlaceholder } from "./components/ModulePlaceholder";
import { MachineryPlanningModule } from "./components/MachineryPlanningModule";
import { InventoryModule } from "./components/InventoryModule";
import { ProductsMachineryModule } from "./components/ProductsMachineryModule";
import { FactoryVisualizationModule } from "./components/FactoryVisualizationModule";
import { ScenarioReportsModule } from "./components/ScenarioReportsModule";
import { ProductionOptimizationModule } from "./components/ProductionOptimizationModule";
import { LoginPage } from "./components/LoginPage";
import { useAuth } from "./lib/auth-context";
import { modules } from "./lib/modules";

export default function Home() {
  const { isLoading, isAuthenticated, user, logout } = useAuth();
  const [units, setUnits] = useState<ProjectUnits | null>(null);
  useEffect(() => {
    if (!isAuthenticated) { setUnits(null); return; }
    let active = true;
    authenticatedFetch(`${process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1"}/settings/units`, { cache: "no-store" })
      .then((res) => res.ok ? res.json() : Promise.reject()).then((data: ProjectUnits) => { if (active) setUnits(data); }).catch(() => { if (active) setUnits(null); });
    return () => { active = false; };
  }, [isAuthenticated]);
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [activeModule, setActiveModule] = useState("context");
  const active = modules.find((module) => module.id === activeModule) ?? modules[0];

  const selectModule = (id: string) => {
    setActiveModule(id);
    setIsMenuOpen(false);
  };

  // ── Auth loading state ────────────────────────────────────────────────────
  if (isLoading) {
    return (
      <div className="auth-loading" role="status" aria-label="Cargando sesión">
        <Loader2 size={36} className="auth-loading-spinner" />
        <span style={{ color: "#728096", fontSize: 13 }}>Cargando…</span>
      </div>
    );
  }

  // ── Not authenticated – show login ─────────────────────────────────────────
  if (!isAuthenticated) {
    return <LoginPage />;
  }

  // ── Authenticated – main app ───────────────────────────────────────────────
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
        <div className="topbar-actions">
          <span className="environment"><span className="connection-dot" />Local</span>
          {user && (
            <span style={{ color: "#58677c", fontSize: 12, fontWeight: 600 }}>{user.username}</span>
          )}
          <button
            className="icon-button"
            aria-label="Configuración"
            title="Configuración"
            onClick={() => selectModule("settings")}
          >
            <Settings2 size={20} />
          </button>
          <button
            className="icon-button"
            aria-label="Cerrar sesión"
            title="Cerrar sesión"
            onClick={() => void logout()}
            style={{ color: "#516176" }}
          >
            <LogOut size={20} />
          </button>
        </div>
      </header>

      <div className="dashboard-content">
        {units && active.id !== "settings" && <p className="project-units-indicator">Unidades actuales del proyecto: USD · tiempo: {timeLabels[units.time_unit] ?? "Sin confirmar"} · cantidad: {quantityLabels[units.quantity_unit] ?? "Sin confirmar"}. Las corridas guardadas conservan sus propios supuestos.</p>}
        {active.id === "settings" ? <SettingsModule onSaved={setUnits} /> : active.id === "context" ? <ContextModule onNavigate={selectModule} /> : active.id === "model" ? <ModelModule /> : active.id === "etl" ? <EtlModule /> : active.id === "products" ? <ProductsMachineryModule /> : active.id === "demand" ? <DemandSalesModule /> : active.id === "costs" ? <EconomicAnalysisModule /> : active.id === "optimization" ? <ProductionOptimizationModule /> : active.id === "planning" ? <MachineryPlanningModule /> : active.id === "inventory" ? <InventoryModule /> : active.id === "simulation" ? <FactoryVisualizationModule /> : active.id === "scenarios" ? <ScenarioReportsModule key="scenarios" mode="scenarios" /> : active.id === "reports" ? <ScenarioReportsModule key="reports" mode="reports" /> : <ModulePlaceholder module={active} />}
      </div>
    </section>
  </main>;
}
