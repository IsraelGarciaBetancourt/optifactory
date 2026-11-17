"use client";

import { ModuleGuide } from "./ModuleGuide";
import { useEffect, useState } from "react";
import { Settings2 } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import { useAuth } from "../lib/auth-context";
import { quantityLabels, timeLabels, type ProjectUnits } from "../lib/project-units";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export function SettingsModule({ onSaved }: { onSaved: (units: ProjectUnits) => void }) {
  const { user } = useAuth();
  const [units, setUnits] = useState<ProjectUnits | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    let alive = true;
    authenticatedFetch(`${api}/settings/units`, { cache: "no-store" }).then(async (res) => {
      if (!res.ok) throw new Error("No se pudo cargar la configuración.");
      return await res.json() as ProjectUnits;
    }).then((data) => { if (alive) setUnits(data); }).catch((err) => { if (alive) setError(err.message); });
    return () => { alive = false; };
  }, []);
  async function save() {
    if (!units) return;
    setSaving(true); setError(""); setMessage("");
    try {
      const res = await authenticatedFetch(`${api}/settings/units`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ time_unit: units.time_unit, quantity_unit: units.quantity_unit }) });
      if (!res.ok) throw new Error("No se pudo guardar la configuración. Verifica tus permisos.");
      const data = await res.json() as ProjectUnits;
      setUnits(data); onSaved(data); setMessage("Configuración guardada para nuevas ejecuciones.");
    } catch (err) { setError(err instanceof Error ? err.message : "No se pudo guardar."); }
    finally { setSaving(false); }
  }
  return <div className="module-view">
    <section className="module-hero"><div className="module-hero-copy"><p className="eyebrow">Proyecto</p><div className="module-title-row"><span><Settings2 size={23} /></span><h1>Configuración de unidades</h1></div><p>Elige las unidades de tiempo y cantidad para interpretar correctamente los próximos planes.</p></div></section>
    <ModuleGuide moduleId="settings" />
    <section className="data-caveat"><div><strong>La configuración no convierte valores</strong><p>Seleccionar horas o metros interpreta los números existentes en esa unidad; no transforma los datos ni confirma su origen. Tiempo de proceso y capacidad deben usar la misma escala. Consulta la fuente antes de escoger una unidad.</p></div></section>
    {error && <section className="resource-state error" role="alert">{error}</section>}
    {units && <section className="optimization-panel"><h2>Unidades del proyecto</h2><div className="scenario-inputs">
      <label>Moneda<input value="Dólar estadounidense (USD)" disabled /></label>
      <label>Tiempo y capacidad<select value={units.time_unit} disabled={user?.role !== "admin"} onChange={(e) => { setMessage(""); setUnits({ ...units, time_unit: e.target.value as ProjectUnits["time_unit"] }); }}>{Object.entries(timeLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Cantidad de producto<select value={units.quantity_unit} disabled={user?.role !== "admin"} onChange={(e) => { setMessage(""); setUnits({ ...units, quantity_unit: e.target.value as ProjectUnits["quantity_unit"] }); }}>{Object.entries(quantityLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
    </div><p>La moneda permanece en USD por la decisión acordada. Las unidades elegidas son supuestos del proyecto. Cada nuevo plan guarda su configuración; las anteriores conservan sus propias unidades o se muestran como no registradas.</p>
    {user?.role === "admin" ? <button className="optimization-run-button" type="button" disabled={saving} onClick={save}>{saving ? "Guardando…" : "Guardar configuración"}</button> : <p>Solo un administrador puede modificar estas unidades.</p>}{message && <p role="status">{message}</p>}</section>}
    {!units && !error && <p>Cargando configuración…</p>}
  </div>;
}
