"use client";

import { ModuleGuide, ModuleRecovery } from "./ModuleGuide";

import { authenticatedFetch } from "../lib/api";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  AlertTriangle, CalendarRange, CheckCircle2, ChevronRight, Clock3, Database,
  Factory, Gauge, GitBranch, PackageSearch, RefreshCw, Search,
} from "lucide-react";

import type {
  MachineResource,
  ImportedSimulation,
  NumericValue,
  ProductionResourcesOverview,
  ProductResource,
} from "../lib/production-resources-types";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
type ResourceTab = "products" | "machines" | "capacity";

function numeric(value: NumericValue | null | undefined) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function formatNumber(value: NumericValue | null | undefined, maximumFractionDigits = 2) {
  return numeric(value).toLocaleString("es-PE", { maximumFractionDigits });
}

function formatDate(value: string) {
  return new Date(value).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

export function ProductsMachineryModule() {
  const [data, setData] = useState<ProductionResourcesOverview | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<ResourceTab>("products");
  const [query, setQuery] = useState("");
  const [selectedProductCode, setSelectedProductCode] = useState<string | null>(null);
  const [selectedMachineCode, setSelectedMachineCode] = useState<string | null>(null);
  const [periodFilter, setPeriodFilter] = useState("all");

  const loadResources = useCallback(async () => {
    setIsLoading(true);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/production-resources/overview`, { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudieron consultar los recursos productivos.");
      const overview = payload as ProductionResourcesOverview;
      setData(overview);
      setSelectedProductCode((current) => current && overview.products.some((item) => item.product_code === current) ? current : overview.products[0]?.product_code ?? null);
      setSelectedMachineCode((current) => current && overview.machines.some((item) => item.machine_code === current) ? current : overview.machines[0]?.machine_code ?? null);
      setError(null);
    } catch (loadError) {
      setData(null);
      setError(loadError instanceof Error ? loadError.message : "No se pudieron consultar los recursos productivos.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => { loadResources(); }, [loadResources]);

  const normalizedQuery = query.trim().toLocaleLowerCase("es");
  const visibleProducts = useMemo(() => data?.products.filter((item) => item.product_code.toLocaleLowerCase("es").includes(normalizedQuery)) ?? [], [data, normalizedQuery]);
  const visibleMachines = useMemo(() => data?.machines.filter((item) => item.machine_code.toLocaleLowerCase("es").includes(normalizedQuery)) ?? [], [data, normalizedQuery]);
  const selectedProduct = visibleProducts.find((item) => item.product_code === selectedProductCode) ?? visibleProducts[0];
  const selectedMachine = visibleMachines.find((item) => item.machine_code === selectedMachineCode) ?? visibleMachines[0];

  const capacityRows = useMemo(() => {
    if (!data) return [];
    return data.machines.flatMap((machine) => {
      const first = machine.capacities.find((capacity) => capacity.period === data.periods[0]);
      if (!first) return [];
      return data.periods.filter((period) => periodFilter === "all" || period === Number(periodFilter))
        .map((period) => ({ machine_code: machine.machine_code, period, regular_time: first.regular_time, overtime: first.overtime }));
    });
  }, [data, periodFilter]);
  const maxCapacity = Math.max(1, ...capacityRows.map((item) => numeric(item.regular_time) + numeric(item.overtime)));

  const selectTab = (tab: ResourceTab) => {
    setActiveTab(tab);
    setQuery("");
  };

  return <div className="module-view resources-module-view">
    <section className="module-hero">
      <div className="module-hero-copy"><p className="eyebrow">Módulo 02</p><div className="module-title-row"><span><PackageSearch size={23} /></span><h1>Productos y maquinaria</h1></div><p>Busca un producto o una máquina para conocer sus operaciones, tiempos y capacidad de trabajo.</p></div>
      <span className="module-status available"><span className="connection-dot" />Operativo</span>
    </section>
    <ModuleGuide moduleId="products" />

    {data && <section className="active-source-strip"><Database size={17} /><div><small>Archivo activo</small><strong>{data.dataset.original_filename}</strong></div><span>{data.dataset.version}</span><span>Actualizado {formatDate(data.dataset.created_at)}</span><button type="button" onClick={loadResources} disabled={isLoading} aria-label="Actualizar módulo"><RefreshCw size={16} className={isLoading ? "is-spinning" : ""} /></button></section>}

    <section className="resource-metric-grid" aria-label="Resumen de recursos productivos">
      <ResourceMetric icon={<PackageSearch size={19} />} label="Productos" value={data?.summary.product_count} detail={`${data?.summary.route_relation_count ?? 0} operaciones de ruta`} loading={isLoading} />
      <ResourceMetric icon={<Factory size={19} />} label="Máquinas" value={data?.summary.machine_count} detail={`${data?.summary.compatibility_count ?? 0} compatibilidades`} loading={isLoading} />
      <ResourceMetric icon={<GitBranch size={19} />} label="Etapas" value={data?.summary.stage_count} detail="Secuencias por producto" loading={isLoading} />
      <ResourceMetric icon={<CalendarRange size={19} />} label="Periodos" value={data?.summary.period_count} detail={`${data?.summary.capacity_record_count ?? 0} registros de capacidad`} loading={isLoading} />
    </section>

    {error && <section className="resource-state error"><AlertTriangle size={24} /><div><strong>No se pudo abrir el módulo</strong><p>{error}</p></div><button type="button" onClick={loadResources}>Reintentar</button></section>}
    {error && <ModuleRecovery needsPlan={false} />}
    {isLoading && !data && <section className="resource-state"><RefreshCw className="is-spinning" size={24} /><div><strong>Cargando productos y maquinaria</strong><p>Buscando los datos del archivo activo.</p></div></section>}

    {data && <>
      <section className="resource-tabs" aria-label="Secciones del módulo">
        <button type="button" className={activeTab === "products" ? "active" : ""} onClick={() => selectTab("products")}><PackageSearch size={17} />Productos y rutas</button>
        <button type="button" className={activeTab === "machines" ? "active" : ""} onClick={() => selectTab("machines")}><Factory size={17} />Máquinas</button>
        <button type="button" className={activeTab === "capacity" ? "active" : ""} onClick={() => selectTab("capacity")}><Gauge size={17} />Capacidad constante</button>
      </section>

      {activeTab !== "capacity" && <label className="resource-search"><Search size={17} aria-hidden="true" /><span>Buscar por código</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={activeTab === "products" ? "Buscar producto…" : "Buscar máquina…"} /></label>}

      {activeTab === "products" && <ProductsView products={visibleProducts} selected={selectedProduct} simulation={data.simulation} onSelect={setSelectedProductCode} />}
      {activeTab === "machines" && <MachinesView machines={visibleMachines} selected={selectedMachine} simulation={data.simulation} onSelect={setSelectedMachineCode} />}
      {activeTab === "capacity" && <CapacityView data={data} rows={capacityRows} periodFilter={periodFilter} maxCapacity={maxCapacity} onPeriodChange={setPeriodFilter} />}

      <section className="data-caveat"><AlertTriangle size={18} /><div><strong>Interpretación de los datos</strong><p>La capacidad del modelo se fija por máquina con los valores del primer periodo. {data.simulation ? "Las asignaciones de etapa a máquina y las posiciones provienen de las hojas de simulación importadas; son propuestas que deben validarse con la fábrica." : "Este dataset no contiene asignaciones de simulación: importa y activa el Excel actualizado para consultarlas aquí y en el módulo 09."} La unidad física no está confirmada.</p></div></section>
    </>}
  </div>;
}

function ResourceMetric({ icon, label, value, detail, loading }: { icon: ReactNode; label: string; value: number | undefined; detail: string; loading: boolean }) {
  return <article><span className="resource-metric-icon">{icon}</span><div><small>{label}</small><strong>{loading ? "…" : value ?? 0}</strong><p>{detail}</p></div></article>;
}

function ProductsView({ products, selected, simulation, onSelect }: { products: ProductResource[]; selected: ProductResource | undefined; simulation?: ImportedSimulation | null; onSelect: (code: string) => void }) {
  const profile = simulation?.products.find((item) => item.code === selected?.product_code);
  return <section className="resource-browser">
    <aside className="resource-list-panel"><div className="resource-list-heading"><span>Catálogo</span><strong>{products.length} productos</strong></div><div className="resource-list">
      {products.map((product) => <button type="button" className={selected?.product_code === product.product_code ? "selected" : ""} key={product.product_code} onClick={() => onSelect(product.product_code)}><span className="resource-code">{product.product_code}</span><div><strong>Producto {product.product_code}</strong><small>{product.route.length} etapas · {product.machines.length} máquinas</small></div><ChevronRight size={16} /></button>)}
      {!products.length && <p className="list-empty">No hay productos que coincidan.</p>}
    </div></aside>
    <div className="resource-detail-panel">{selected ? <>
      <div className="resource-detail-heading"><div><p className="eyebrow">Detalle del producto</p><h2>Producto {selected.product_code}</h2></div><span><CheckCircle2 size={14} />Datos importados</span></div>
      <section className="detail-block"><div className="detail-block-heading"><div><GitBranch size={18} /><span><strong>Ruta de fabricación</strong><small>{profile ? "Asignación propuesta importada del Excel" : "Orden lógico de etapas"}</small></span></div><b>{selected.route.length} etapas</b></div><div className="route-flow">{selected.route.map((step, index) => { const operation = profile?.operations.find((item) => item.stage === step.stage && item.order === step.sequence_order); return <div className="route-step-wrap" key={`${step.stage}-${step.sequence_order}`}><div className="route-step"><small>Orden {step.sequence_order}</small><strong>Etapa {step.stage}</strong>{operation && <small>Máquina {operation.machine}</small>}</div>{index < selected.route.length - 1 && <ChevronRight size={17} />}</div>; })}</div></section>
      {profile && <section className="detail-block"><div className="detail-block-heading"><div><Clock3 size={18} /><span><strong>Datos para la simulación</strong><small>Valores importados del Excel · {profile.enabled ? "producto habilitado" : "producto deshabilitado"}</small></span></div></div><div className="machine-summary"><article><small>Cantidad propuesta</small><strong>{formatNumber(profile.quantity, 6)}</strong><span>unidades del modelo</span></article><article><small>Cantidad por lote</small><strong>{formatNumber(profile.batchSize, 6)}</strong><span>unidades del modelo</span></article><article><small>Tiempo entre llegadas</small><strong>{formatNumber(profile.arrivalInterval, 6)}</strong><span>primera llegada: {formatNumber(profile.firstArrival, 6)}</span></article></div><div className="resource-table"><table><thead><tr><th scope="col">Orden</th><th scope="col">Etapa</th><th scope="col">Máquina propuesta</th><th scope="col">Tiempo por unidad</th><th scope="col">Traslado siguiente</th></tr></thead><tbody>{profile.operations.map((operation) => <tr key={`${operation.order}-${operation.stage}`}><td>{operation.order}</td><td>{operation.stage}</td><td><span className="table-code">{operation.machine}</span></td><td>{formatNumber(operation.timePerUnit, 6)}</td><td>{operation.transferTime == null ? "Fin de ruta" : formatNumber(operation.transferTime, 6)}</td></tr>)}</tbody></table></div><p className="resource-simulation-note">{profile.origin} Las asignaciones de máquinas son propuestas; la unidad física del tiempo no está confirmada.</p><div className="resource-table"><table><thead><tr><th scope="col">Material de entrada</th><th scope="col">Consumo por unidad</th><th scope="col">Unidad</th></tr></thead><tbody>{profile.materials.map((item) => <tr key={item.material}><td>{item.material}</td><td>{formatNumber(item.perUnit, 6)}</td><td>{item.unit}</td></tr>)}</tbody></table></div></section>}
      <section className="detail-block"><div className="detail-block-heading"><div><Factory size={18} /><span><strong>Máquinas asociadas</strong><small>Compatibilidad y tiempo de proceso</small></span></div><b>{selected.machines.length} equipos</b></div><div className="resource-table"><table><thead><tr><th scope="col">Máquina</th><th scope="col">Tiempo de proceso</th><th scope="col">Unidad</th></tr></thead><tbody>{selected.machines.map((machine) => <tr key={machine.machine_code}><td><span className="table-code">{machine.machine_code}</span></td><td>{machine.production_time === null ? "Sin valor" : formatNumber(machine.production_time, 6)}</td><td><span className="unknown-unit">No confirmada</span></td></tr>)}</tbody></table></div></section>
    </> : <div className="detail-empty"><PackageSearch size={28} /><strong>Selecciona un producto</strong></div>}</div>
  </section>;
}

function MachinesView({ machines, selected, simulation, onSelect }: { machines: MachineResource[]; selected: MachineResource | undefined; simulation?: ImportedSimulation | null; onSelect: (code: string) => void }) {
  const first = selected?.capacities[0];
  const position = selected ? simulation?.machines[selected.machine_code] : undefined;
  const assigned = selected ? simulation?.products.flatMap((product) => product.operations.filter((operation) => operation.machine === selected.machine_code).map((operation) => ({ product: product.code, ...operation }))) ?? [] : [];
  return <section className="resource-browser">
    <aside className="resource-list-panel"><div className="resource-list-heading"><span>Equipos</span><strong>{machines.length} máquinas</strong></div><div className="resource-list">
      {machines.map((machine) => <button type="button" className={selected?.machine_code === machine.machine_code ? "selected" : ""} key={machine.machine_code} onClick={() => onSelect(machine.machine_code)}><span className="resource-code machine"><Factory size={16} /></span><div><strong>{machine.machine_code}</strong><small>{machine.products.length} productos · {machine.capacities.length} periodos</small></div><ChevronRight size={16} /></button>)}
      {!machines.length && <p className="list-empty">No hay máquinas que coincidan.</p>}
    </div></aside>
    <div className="resource-detail-panel">{selected ? <>
      <div className="resource-detail-heading"><div><p className="eyebrow">Ficha de equipo</p><h2>Máquina {selected.machine_code}</h2></div><span><CheckCircle2 size={14} />En el archivo activo</span></div>
      <div className="machine-summary"><article><small>Capacidad regular por periodo</small><strong>{first ? formatNumber(first.regular_time) : "Sin dato"}</strong><span>unidad original</span></article><article><small>Capacidad extra por periodo</small><strong>{first ? formatNumber(first.overtime) : "Sin dato"}</strong><span>unidad original</span></article><article><small>Productos asociados</small><strong>{selected.products.length}</strong><span>compatibilidades</span></article></div>
      {position && <section className="detail-block"><div className="detail-block-heading"><div><GitBranch size={18} /><span><strong>Asignaciones para la simulación</strong><small>Propuestas importadas del Excel</small></span></div><b>{assigned.length} operaciones</b></div><p className="resource-simulation-note">Posición visual propuesta: X {formatNumber(position.x, 6)} · Z {formatNumber(position.z, 6)}. {position.origin}</p><div className="resource-table"><table><thead><tr><th scope="col">Producto</th><th scope="col">Orden</th><th scope="col">Etapa</th><th scope="col">Tiempo por unidad</th></tr></thead><tbody>{assigned.map((item) => <tr key={`${item.product}-${item.order}-${item.stage}`}><td>{item.product}</td><td>{item.order}</td><td>{item.stage}</td><td>{formatNumber(item.timePerUnit, 6)}</td></tr>)}</tbody></table></div>{assigned.length === 0 && <p className="resource-simulation-note">No hay etapas asignadas a esta máquina en el escenario importado.</p>}</section>}
      <section className="detail-block"><div className="detail-block-heading"><div><PackageSearch size={18} /><span><strong>Productos procesables</strong><small>Tiempo por producto y máquina</small></span></div></div><div className="machine-products">{selected.products.map((product) => <article key={product.product_code}><span>{product.product_code}</span><div><small>Tiempo de proceso</small><strong>{product.production_time === null ? "Sin valor" : formatNumber(product.production_time, 6)}</strong></div></article>)}</div></section>
      <section className="detail-block"><div className="detail-block-heading"><div><Clock3 size={18} /><span><strong>Capacidad constante aplicada</strong><small>Valores del primer periodo; fuente variable disponible abajo</small></span></div><b>{selected.capacities.length} periodos</b></div><div className="resource-table compact"><table><thead><tr><th scope="col">Periodo</th><th scope="col">Regular</th><th scope="col">Extra</th><th scope="col">Total</th></tr></thead><tbody>{selected.capacities.map((capacity) => <tr key={capacity.period}><td>Periodo {capacity.period}</td><td>{first ? formatNumber(first.regular_time) : "Sin dato"}</td><td>{first ? formatNumber(first.overtime) : "Sin dato"}</td><td><strong>{first ? formatNumber(numeric(first.regular_time) + numeric(first.overtime)) : "Sin dato"}</strong></td></tr>)}</tbody></table></div></section>
      <details className="detail-block"><summary>Ver disponibilidades originales del Excel</summary><p>Estos valores del archivo varían por periodo; el modelo actual utiliza los del primer periodo.</p><div className="resource-table compact"><table><thead><tr><th scope="col">Periodo</th><th scope="col">Regular original</th><th scope="col">Extra original</th></tr></thead><tbody>{selected.capacities.map((item) => <tr key={item.period}><td>{item.period}</td><td>{formatNumber(item.regular_time)}</td><td>{formatNumber(item.overtime)}</td></tr>)}</tbody></table></div></details>
    </> : <div className="detail-empty"><Factory size={28} /><strong>Selecciona una máquina</strong></div>}</div>
  </section>;
}

function CapacityView({ data, rows, periodFilter, maxCapacity, onPeriodChange }: { data: ProductionResourcesOverview; rows: Array<{ machine_code: string; period: number; regular_time: NumericValue; overtime: NumericValue }>; periodFilter: string; maxCapacity: number; onPeriodChange: (period: string) => void }) {
  const regularTotal = rows.reduce((total, row) => total + numeric(row.regular_time), 0);
  const overtimeTotal = rows.reduce((total, row) => total + numeric(row.overtime), 0);
  return <section className="capacity-panel">
    <div className="capacity-heading"><div><p className="eyebrow">Disponibilidad productiva</p><h2>Capacidad constante por máquina</h2><p>Se repite la disponibilidad regular y extraordinaria del primer periodo para cada máquina. Es un supuesto del modelo; no implica una cantidad diferente de fábricas. Los datos originales se pueden consultar en la ficha de cada máquina.</p></div><label>Periodo<select value={periodFilter} onChange={(event) => onPeriodChange(event.target.value)}><option value="all">Todos los periodos</option>{data.periods.map((period) => <option value={period} key={period}>Periodo {period}</option>)}</select></label></div>
    <div className="capacity-summary"><article><small>Capacidad regular acumulada</small><strong>{formatNumber(regularTotal)}</strong></article><article><small>Capacidad extraordinaria acumulada</small><strong>{formatNumber(overtimeTotal)}</strong></article><article><small>Capacidad combinada acumulada</small><strong>{formatNumber(regularTotal + overtimeTotal)}</strong></article><article><small>Registros mostrados</small><strong>{rows.length}</strong></article></div>
    <div className="resource-table capacity-table"><table><thead><tr><th scope="col">Máquina</th><th scope="col">Periodo</th><th scope="col">Capacidad regular</th><th scope="col">Capacidad extra</th><th scope="col">Composición disponible</th></tr></thead><tbody>{rows.map((row) => { const regular = numeric(row.regular_time); const overtime = numeric(row.overtime); return <tr key={`${row.machine_code}-${row.period}`}><td><span className="table-code">{row.machine_code}</span></td><td>{row.period}</td><td>{formatNumber(regular)}</td><td>{formatNumber(overtime)}</td><td><div className="capacity-bar" aria-label={`Capacidad total ${formatNumber(regular + overtime)}`}><span className="regular" style={{ width: `${(regular / maxCapacity) * 100}%` }} /><span className="overtime" style={{ width: `${(overtime / maxCapacity) * 100}%` }} /></div></td></tr>; })}</tbody></table></div>
    <div className="capacity-legend"><span><i className="regular" />Regular</span><span><i className="overtime" />Extraordinaria</span><small>Unidad original no confirmada</small></div>
  </section>;
}
