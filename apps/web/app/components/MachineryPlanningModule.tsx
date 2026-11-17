"use client";

import { ModuleGuide, ModuleRecovery } from "./ModuleGuide";

import { authenticatedFetch } from "../lib/api";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle, Clock3, Database, DollarSign, Factory, Gauge, PackageSearch,
  RefreshCw, TimerReset, TriangleAlert,
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";

import type {
  MachineryNumeric,
  MachineryPlanningOverview,
} from "../lib/machinery-planning-types";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

function numeric(value: MachineryNumeric | null | undefined) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function number(value: MachineryNumeric | null | undefined, digits = 2) {
  return numeric(value).toLocaleString("es-PE", { maximumFractionDigits: digits });
}

function percent(value: MachineryNumeric | null | undefined) {
  return `${number(value)}%`;
}

function usd(value: MachineryNumeric | null | undefined) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(numeric(value));
}

function date(value: string) {
  return new Date(value).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

const statusLabels = { critical: "Crítica", high: "Alta", normal: "Normal", idle: "Sin carga" };

export function MachineryPlanningModule() {
  const [data, setData] = useState<MachineryPlanningOverview | null>(null);
  const [selectedPeriod, setSelectedPeriod] = useState(1);
  const [selectedMachine, setSelectedMachine] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadPlanning = useCallback(async (runId?: string) => {
    setIsLoading(true);
    try {
      const query = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
      const response = await authenticatedFetch(`${apiBaseUrl}/machinery-planning/overview${query}`, { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo consultar la planificación de maquinaria.");
      const overview = payload as MachineryPlanningOverview;
      setData(overview);
      setSelectedPeriod((current) => overview.periods.includes(current) ? current : overview.periods[0] ?? 1);
      setSelectedMachine((current) => overview.machines.includes(current) ? current : overview.machine_summaries[0]?.machine_code ?? overview.machines[0] ?? "");
      setError(null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "No se pudo consultar la planificación de maquinaria.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => { loadPlanning(); }, [loadPlanning]);

  const periodRows = useMemo(() => data?.machine_periods.filter((row) => row.period === selectedPeriod) ?? [], [data, selectedPeriod]);
  const machineRows = useMemo(() => data?.machine_periods.filter((row) => row.machine_code === selectedMachine).sort((a, b) => a.period - b.period) ?? [], [data, selectedMachine]);
  const machineSummary = data?.machine_summaries.find((row) => row.machine_code === selectedMachine);
  const productLoads = useMemo(() => data?.product_machine_loads.filter((row) => row.machine_code === selectedMachine).sort((a, b) => a.period - b.period || numeric(b.calculated_load) - numeric(a.calculated_load)) ?? [], [data, selectedMachine]);
  const bottlenecks = useMemo(() => [...(data?.machine_periods ?? [])].sort((a, b) => numeric(b.utilization_pct) - numeric(a.utilization_pct)).slice(0, 10), [data]);

  const periodChart = periodRows.map((row) => ({
    machine: row.machine_code,
    regular: numeric(row.regular_used),
    overtime: numeric(row.overtime_used),
    free: numeric(row.free_capacity),
  }));
  const machineChart = machineRows.map((row) => ({
    period: `P${row.period}`,
    utilization: numeric(row.utilization_pct),
    overtime: numeric(row.overtime_used),
  }));

  return <div className="module-view machinery-planning-view">
    <section className="module-hero">
      <div className="module-hero-copy"><p className="eyebrow">Módulo 06</p><div className="module-title-row"><span><Clock3 size={23} /></span><h1>Planificación de maquinaria</h1></div><p>Consulta cuánto trabajo tiene cada máquina, cuánta capacidad queda disponible y dónde se usa capacidad extraordinaria.</p></div>
      <span className="module-status available"><span className="connection-dot" />Operativo</span>
    </section>
    <ModuleGuide moduleId="planning" />

    {data && data.selected_run.capacity_policy !== "first_period_constant_per_machine" && <section className="data-caveat"><div><strong>Plan calculado con reglas anteriores</strong><p>Esta ejecución no registra la política actual de capacidad constante; puede usar los valores variables del archivo. Ejecuta de nuevo el optimizador para aplicar la regla vigente.</p></div></section>}
    {data && <section className="active-source-strip"><Database size={17} /><div><small>Resultado seleccionado</small><strong>{data.dataset.original_filename}</strong></div><span>Escenario {data.selected_run.scenario} · {data.selected_run.contract_code} {percent(numeric(data.selected_run.flexibility) * 100)}</span><span>{data.selected_run.solver_name} {data.selected_run.solver_version ?? ""}</span><button type="button" onClick={() => loadPlanning(data.selected_run.id)} disabled={isLoading} aria-label="Actualizar módulo"><RefreshCw size={16} className={isLoading ? "is-spinning" : ""} /></button></section>}

    {error && <section className="resource-state error"><AlertTriangle size={24} /><div><strong>No se pudo abrir el módulo</strong><p>{error}</p></div><button type="button" onClick={() => loadPlanning()}>Reintentar</button></section>}
    {error && <ModuleRecovery needsPlan={true} />}
    {isLoading && !data && <section className="resource-state"><RefreshCw className="is-spinning" size={24} /><div><strong>Cargando planificación</strong><p>Buscando planes guardados y carga de máquinas.</p></div></section>}

    {data && <>
      <section className="planning-run-selector">
        <div><p className="eyebrow">Plan de origen</p><strong>Plan de producción guardado</strong><small>Finalizada {data.selected_run.finished_at ? date(data.selected_run.finished_at) : date(data.selected_run.created_at)}</small></div>
        <label>Selecciona un plan<select value={data.selected_run.id} onChange={(event) => loadPlanning(event.target.value)} disabled={isLoading}>{data.available_runs.map((run) => <option value={run.id} key={run.id}>Escenario {run.scenario} · {run.contract_code} {percent(numeric(run.flexibility) * 100)} · {usd(run.objective_value)}</option>)}</select></label>
      </section>

      <section className="resource-metric-grid planning-metrics">
        <PlanningMetric icon={<Gauge size={19} />} label="Capacidad utilizada en todo el plan" value={percent(data.summary.overall_utilization_pct)} detail={`Máximo ${percent(data.summary.max_utilization_pct)}`} />
        <PlanningMetric icon={<TimerReset size={19} />} label="Capacidad extra usada" value={number(data.summary.total_overtime_used)} detail={`${data.summary.machine_periods_with_overtime} casos de máquina y periodo`} />
        <PlanningMetric icon={<TriangleAlert size={19} />} label="Períodos de alta utilización" value={String(data.summary.critical_machine_period_count)} detail={`Máquina y periodo con uso ≥ ${percent(data.assumptions.critical_threshold_pct)}`} />
        <PlanningMetric icon={<DollarSign size={19} />} label="Costo de maquinaria" value={usd(data.summary.total_machine_cost)} detail="Regular + extraordinaria" />
      </section>

      <section className="planning-grid planning-overview-grid">
        <article className="planning-panel">
          <div className="planning-heading"><div><p className="eyebrow">Distribución de capacidad</p><h2>Carga por máquina en el periodo {selectedPeriod}</h2></div><label>Periodo<select value={selectedPeriod} onChange={(event) => setSelectedPeriod(Number(event.target.value))}>{data.periods.map((period) => <option value={period} key={period}>Periodo {period}</option>)}</select></label></div>
          <p className="planning-chart-help">Cada barra representa una máquina. Los colores muestran la capacidad utilizada y la que queda libre en este periodo.</p><div className="planning-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={periodChart}><CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" /><XAxis dataKey="machine" tick={{ fontSize: 12 }} /><YAxis tick={{ fontSize: 12 }} /><Tooltip formatter={(value) => number(value as number)} /><Legend wrapperStyle={{ fontSize: 12 }} /><Bar dataKey="regular" name="Uso regular" stackId="capacity" fill="#356bc4" /><Bar dataKey="overtime" name="Uso extra" stackId="capacity" fill="#ef9f35" /><Bar dataKey="free" name="Capacidad libre" stackId="capacity" fill="#dfe7ef" /></BarChart></ResponsiveContainer></div>
        </article>

        <article className="planning-panel bottleneck-panel">
          <div className="planning-heading"><div><p className="eyebrow">Prioridad operativa</p><h2>Mayores utilizaciones</h2></div><span>10 valores más altos</span></div>
          <p className="planning-chart-help">Selecciona un caso para consultar esa máquina y periodo.</p><div className="bottleneck-list">{bottlenecks.map((row) => <button type="button" key={`${row.machine_code}-${row.period}`} onClick={() => { setSelectedMachine(row.machine_code); setSelectedPeriod(row.period); }}><span className={`planning-status ${row.status}`}>{statusLabels[row.status]}</span><div><strong>{row.machine_code} · Periodo {row.period}</strong><small>{number(row.total_used)} usados · {number(row.free_capacity)} libres</small></div><b>{percent(row.utilization_pct)}</b></button>)}</div>
        </article>
      </section>

      <section className="planning-panel period-detail">
        <div className="planning-heading"><div><p className="eyebrow">Detalle del periodo {selectedPeriod}</p><h2>Capacidad utilizada y disponible</h2></div><span>{periodRows.length} máquinas</span></div>
        <div className="resource-table planning-table"><table><thead><tr><th scope="col">Máquina</th><th scope="col">Regular usada / capacidad</th><th scope="col">Extra usada / capacidad</th><th scope="col">Uso total</th><th scope="col">Capacidad libre</th><th scope="col">Utilización</th><th scope="col">Estado</th></tr></thead><tbody>{periodRows.map((row) => <tr key={row.machine_code}><td><button className="machine-link" type="button" onClick={() => setSelectedMachine(row.machine_code)}>{row.machine_code}</button></td><td>{number(row.regular_used)} / {number(row.regular_capacity)}</td><td>{number(row.overtime_used)} / {number(row.overtime_capacity)}</td><td>{number(row.total_used)}</td><td>{number(row.free_capacity)}</td><td><strong>{percent(row.utilization_pct)}</strong></td><td><span className={`planning-status ${row.status}`}>{statusLabels[row.status]}</span></td></tr>)}</tbody></table></div>
      </section>

      <section className="planning-panel machine-detail-panel">
        <div className="planning-heading"><div><p className="eyebrow">Seguimiento por equipo</p><h2>Máquina {selectedMachine}</h2></div><label>Máquina<select value={selectedMachine} onChange={(event) => setSelectedMachine(event.target.value)}>{data.machines.map((machine) => <option value={machine} key={machine}>{machine}</option>)}</select></label></div>
        {machineSummary && <div className="machine-planning-summary"><article><small>Uso en todo el plan</small><strong>{percent(machineSummary.utilization_pct)}</strong></article><article><small>Pico por periodo</small><strong>{percent(machineSummary.max_period_utilization_pct)}</strong></article><article><small>Capacidad libre</small><strong>{number(machineSummary.total_free_capacity)}</strong></article><article><small>Uso extraordinario</small><strong>{number(machineSummary.overtime_used)}</strong></article><article><small>Costo modelado</small><strong>{usd(machineSummary.machine_cost)}</strong></article></div>}
        <div className="machine-planning-grid">
          <div><p className="planning-chart-help">Porcentaje de capacidad utilizada por esta máquina en cada periodo.</p><div className="planning-chart machine-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={machineChart}><CartesianGrid strokeDasharray="3 3" stroke="#e6ebf2" /><XAxis dataKey="period" tick={{ fontSize: 12 }} /><YAxis domain={[0, 100]} tick={{ fontSize: 12 }} unit="%" /><Tooltip formatter={(value) => percent(value as number)} /><Line type="monotone" dataKey="utilization" name="Utilización" stroke="#1b9b87" strokeWidth={2} dot={{ r: 3 }} /></LineChart></ResponsiveContainer></div></div>
          <div className="product-loads"><div className="product-loads-heading"><PackageSearch size={17} /><div><strong>Productos que generan carga</strong><small>Producción × tiempo de proceso</small></div></div><div className="resource-table"><table><thead><tr><th scope="col">Periodo</th><th scope="col">Producto</th><th scope="col">Carga</th><th scope="col">Participación</th></tr></thead><tbody>{productLoads.map((row) => <tr key={`${row.period}-${row.product_code}`}><td>{row.period}</td><td><span className="table-code">{row.product_code}</span></td><td>{number(row.calculated_load)}</td><td>{percent(row.share_of_machine_load_pct)}</td></tr>)}</tbody></table></div></div>
        </div>
      </section>

      <section className="data-caveat planning-caveat"><AlertTriangle size={18} /><div><strong>Planificación agregada, no secuenciación detallada</strong><p>La carga se obtiene del plan óptimo del Módulo 05 y se agrupa por máquina y periodo. No asigna turnos, operadores, fechas ni horas de inicio y fin. Los umbrales de 75% y 90% son criterios diagnósticos del proyecto, no valores definidos por el Excel. {data.assumptions.source_unit_rule}</p></div></section>
    </>}
  </div>;
}

function PlanningMetric({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: string; detail: string }) {
  return <article><span className="resource-metric-icon planning">{icon}</span><div><small>{label}</small><strong>{value}</strong><p>{detail}</p></div></article>;
}
