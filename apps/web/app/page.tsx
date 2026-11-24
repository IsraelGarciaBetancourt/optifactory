"use client";

import { useEffect, useRef, useState } from "react";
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
import { BeforeAfterStochasticModule } from "./components/BeforeAfterStochasticModule";
import { CuyAssistantWidget } from "./components/CuyAssistantWidget";
import { LoginPage } from "./components/LoginPage";
import { useAuth } from "./lib/auth-context";
import { modules } from "./lib/modules";
import { ModuleNavigationContext } from "./components/ModuleGuide";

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
  const navigationDialog = useRef<HTMLDialogElement>(null);
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isCompact, setIsCompact] = useState(false);
  const [activeModule, setActiveModule] = useState("context");
  const active = modules.find((module) => module.id === activeModule) ?? modules[0];

  useEffect(() => {
    const query = window.matchMedia("(max-width: 820px)");
    const update = () => { setIsCompact(query.matches); if (!query.matches) setIsMenuOpen(false); };
    update(); query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  useEffect(() => {
    if (!isAuthenticated) return;
    document.title = `${active.name} · OptiFactory`;
    const frame = window.requestAnimationFrame(() => {
      const heading = document.querySelector<HTMLElement>("#module-content h1");
      heading?.setAttribute("tabindex", "-1");
      heading?.focus({ preventScroll: true });
      window.scrollTo({ top: 0, behavior: "instant" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [activeModule, isAuthenticated]);
  useEffect(() => {
    const dialog = navigationDialog.current;
    if (!dialog || !isCompact) return;
    if (isMenuOpen && !dialog.open) dialog.showModal();
    if (!isMenuOpen && dialog.open) dialog.close();
    if (!isMenuOpen) return;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = overflow; };
  }, [isMenuOpen, isCompact]);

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

  const sidebar = <aside id="module-navigation" className={`sidebar ${isMenuOpen ? "is-open" : ""}`} aria-label="Módulos del sistema" onKeyDown={(event) => { if (event.key === "Escape") setIsMenuOpen(false); }}>
      <div className="brand-row">
        <div className="brand-mark"><Cable size={22} strokeWidth={2.4} /></div>
        <div><strong>OptiFactory</strong><span>Control de producción</span></div>
        <button className="icon-button sidebar-close" onClick={() => setIsMenuOpen(false)} aria-label="Cerrar menú"><X size={20} /></button>
      </div>
      <nav className="module-nav" aria-label="Navegación de módulos">
        <p className="nav-label">Módulos del sistema</p>
        {modules.map((module) => {
          const Icon = module.icon;
          return <div key={module.id}>{({ settings: "Tu espacio", context: "Antes de empezar", etl: "1 · Prepara los datos", optimization: "2 · Calcula y revisa", scenarios: "3 · Explora y comparte" } as Record<string, string>)[module.id] && <p className="nav-group-label">{({ settings: "Tu espacio", context: "Antes de empezar", etl: "1 · Prepara los datos", optimization: "2 · Calcula y revisa", scenarios: "3 · Explora y comparte" } as Record<string, string>)[module.id]}</p>}<button aria-current={activeModule === module.id ? "page" : undefined} className={`module-link ${activeModule === module.id ? "active" : ""}`} key={module.id} onClick={() => selectModule(module.id)}><span className="module-number">{module.number}</span><Icon size={18} /><span>{module.name}</span></button></div>;
        })}
      </nav>
      <div className="sidebar-footer"><span className="connection-dot" />Datos y planes de producción</div>
    </aside>;

  return <ModuleNavigationContext.Provider value={selectModule}><div className="app-shell">
    <a className="skip-link" href="#module-content">Ir al contenido</a>

    {isCompact ? <dialog ref={navigationDialog} className="mobile-navigation" aria-label="Módulos del sistema" onClose={() => setIsMenuOpen(false)} onCancel={() => setIsMenuOpen(false)} onClick={(event) => { if (event.target === event.currentTarget) setIsMenuOpen(false); }}>{sidebar}</dialog> : sidebar}

    <section className="workspace">
      <header className="topbar">
        <button className="icon-button menu-trigger" onClick={() => setIsMenuOpen(true)} aria-label="Abrir menú" aria-expanded={isMenuOpen} aria-controls="module-navigation"><Menu size={23} /></button>
        <div className="breadcrumb"><span>OptiFactory</span><ChevronRight size={15} /><strong>{active.short}</strong></div>
        <div className="topbar-actions">
          <span className="environment">{user?.role === "admin" ? "Administrador" : "Solo consulta"}</span>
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

      <main id="module-content" className="dashboard-content" tabIndex={-1}>
        {units && active.id !== "settings" && <p className="project-units-indicator">Unidades del proyecto: USD · tiempo: {timeLabels[units.time_unit] ?? "Sin confirmar"} · cantidad: {quantityLabels[units.quantity_unit] ?? "Sin confirmar"}. Cada plan conserva las unidades con las que se calculó.</p>}
        {active.id === "settings" ? <SettingsModule onSaved={setUnits} /> : active.id === "context" ? <ContextModule onNavigate={selectModule} /> : active.id === "model" ? <ModelModule /> : active.id === "etl" ? <EtlModule /> : active.id === "products" ? <ProductsMachineryModule /> : active.id === "demand" ? <DemandSalesModule /> : active.id === "costs" ? <EconomicAnalysisModule /> : active.id === "optimization" ? <ProductionOptimizationModule onNavigate={selectModule} /> : active.id === "before-after" ? <BeforeAfterStochasticModule onNavigate={selectModule} /> : active.id === "planning" ? <MachineryPlanningModule /> : active.id === "inventory" ? <InventoryModule /> : active.id === "simulation" ? <FactoryVisualizationModule /> : active.id === "scenarios" ? <ScenarioReportsModule key="scenarios" mode="scenarios" /> : active.id === "reports" ? <ScenarioReportsModule key="reports" mode="reports" /> : <ModulePlaceholder module={active} />}
      </main>
    </section>
    <CuyAssistantWidget activeModule={active.id} />
  </div></ModuleNavigationContext.Provider>;
}
