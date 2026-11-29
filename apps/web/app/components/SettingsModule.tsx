"use client";

import { ModuleGuide } from "./ModuleGuide";
import { useEffect, useState } from "react";
import { KeyRound, Settings2, Sparkles } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import { useAuth } from "../lib/auth-context";
import { quantityLabels, timeLabels, type ProjectUnits } from "../lib/project-units";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

type AssistantConfigStatus = {
  gemini_configured: boolean;
  gemini_key_masked: string;
  gemini_key_source: "ui" | "env" | "none";
  gemini_model: string;
  allowed_models: string[];
  openrouter_configured: boolean;
  active_engine: "gemini-rag" | "openrouter-rag" | "local-rag";
  rag_chunks_indexed: number;
  env_gemini_present: boolean;
};

export function SettingsModule({ onSaved }: { onSaved: (units: ProjectUnits) => void }) {
  const { user } = useAuth();
  const [units, setUnits] = useState<ProjectUnits | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);

  const [aiStatus, setAiStatus] = useState<AssistantConfigStatus | null>(null);
  const [geminiKeyInput, setGeminiKeyInput] = useState("");
  const [geminiModel, setGeminiModel] = useState("gemini-2.5-flash");
  const [aiBusy, setAiBusy] = useState(false);
  const [aiMessage, setAiMessage] = useState("");
  const [aiError, setAiError] = useState("");

  useEffect(() => {
    let alive = true;
    authenticatedFetch(`${api}/settings/units`, { cache: "no-store" }).then(async (res) => {
      if (!res.ok) throw new Error("No se pudo cargar la configuración.");
      return await res.json() as ProjectUnits;
    }).then((data) => { if (alive) setUnits(data); }).catch((err) => { if (alive) setError(err.message); });

    authenticatedFetch(`${api}/settings/assistant`, { cache: "no-store" }).then(async (res) => {
      if (!res.ok) return null;
      return await res.json() as AssistantConfigStatus;
    }).then((data) => {
      if (alive && data) {
        setAiStatus(data);
        setGeminiModel(data.gemini_model);
      }
    }).catch(() => {});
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

  async function saveGemini(clearKey = false) {
    setAiBusy(true); setAiError(""); setAiMessage("");
    try {
      const res = await authenticatedFetch(`${api}/settings/assistant`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          gemini_api_key: clearKey ? null : (geminiKeyInput.trim() || null),
          gemini_model: geminiModel,
          clear_key: clearKey,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "No se pudo guardar la clave de Gemini.");
      setAiStatus(data as AssistantConfigStatus);
      setGeminiKeyInput("");
      setAiMessage(clearKey ? "Clave guardada eliminada. Kusky usará .env o el motor RAG local." : "Configuración de Gemini + RAG guardada y activa de inmediato.");
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "Error al guardar la API key.");
    } finally {
      setAiBusy(false);
    }
  }

  async function testGemini() {
    setAiBusy(true); setAiError(""); setAiMessage("");
    try {
      const res = await authenticatedFetch(`${api}/settings/assistant/test`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "No se pudo probar la conexión.");
      if (data.ok) {
        setAiMessage(String(data.detail));
      } else {
        setAiError(String(data.detail));
      }
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "No se pudo probar Gemini.");
    } finally {
      setAiBusy(false);
    }
  }

  const engineLabel =
    aiStatus?.active_engine === "gemini-rag"
      ? `Gemini (${aiStatus.gemini_model}) + RAG`
      : aiStatus?.active_engine === "openrouter-rag"
        ? "OpenRouter + RAG"
        : "RAG Local (sin API externa)";

  return <div className="module-view">
    <section className="module-hero"><div className="module-hero-copy"><p className="eyebrow">Proyecto</p><div className="module-title-row"><span><Settings2 size={23} /></span><h1>Configuración de unidades e IA</h1></div><p>Elige las unidades del proyecto y configura la API de Gemini para el motor RAG de Kusky.</p></div></section>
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

    <section className="optimization-panel" style={{ marginTop: 18 }}>
      <div className="optimization-panel-heading">
        <div>
          <p className="eyebrow">Kusky IA · Motor RAG sobre todo el software + Excel</p>
          <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <KeyRound size={18} /> API de Gemini para Kusky
          </h2>
        </div>
        <span className="delta-pill positive" style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
          <Sparkles size={13} /> {engineLabel}
        </span>
      </div>
      <p style={{ marginTop: 8 }}>
        Kusky indexa automáticamente todo el software (14 módulos, arquitectura, código API/servicios) y los datos en vivo de cada Excel subido
        {aiStatus ? ` (${aiStatus.rag_chunks_indexed} bloques base indexados + datos en vivo del Excel)` : ""}.
        Pega aquí tu API key de Google AI Studio (Gemini) para activar razonamiento completo sin reiniciar el servidor (también lee <code>GEMINI_API_KEY</code> de <code>.env</code> o Coolify).
      </p>
      {aiStatus && (
        <div className="scenario-inputs" style={{ marginTop: 12 }}>
          <label>
            Estado actual
            <input
              value={
                aiStatus.gemini_configured
                  ? `Configurada (${aiStatus.gemini_key_masked} · origen: ${aiStatus.gemini_key_source === "ui" ? "Configuración" : ".env / VPS"})`
                  : "Sin clave Gemini (usando RAG Local)"
              }
              disabled
            />
          </label>
          <label>
            API Key de Gemini (Google AI Studio)
            <input
              type="password"
              value={geminiKeyInput}
              disabled={user?.role !== "admin" || aiBusy}
              placeholder="AIza... (deja vacío para conservar la actual)"
              onChange={(e) => { setAiMessage(""); setAiError(""); setGeminiKeyInput(e.target.value); }}
            />
          </label>
          <label>
            Modelo Gemini
            <select
              value={geminiModel}
              disabled={user?.role !== "admin" || aiBusy}
              onChange={(e) => { setAiMessage(""); setAiError(""); setGeminiModel(e.target.value); }}
            >
              {(aiStatus.allowed_models ?? ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"]).map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </label>
        </div>
      )}
      {user?.role === "admin" ? (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 14 }}>
          <button className="optimization-run-button" type="button" disabled={aiBusy} onClick={() => void saveGemini(false)}>
            {aiBusy ? "Guardando…" : "Guardar clave Gemini"}
          </button>
          <button className="secondary-action" type="button" disabled={aiBusy} onClick={() => void testGemini()}>
            Probar conexión con Gemini
          </button>
          {aiStatus?.gemini_key_source === "ui" && (
            <button className="secondary-action" type="button" disabled={aiBusy} onClick={() => void saveGemini(true)}>
              Quitar clave guardada
            </button>
          )}
        </div>
      ) : (
        <p style={{ marginTop: 10 }}>Solo un administrador puede actualizar la API key de Gemini.</p>
      )}
      {aiMessage && <p role="status" style={{ color: "#0b6e58", fontWeight: 600, marginTop: 10 }}>{aiMessage}</p>}
      {aiError && <p role="alert" style={{ color: "#b91c3c", fontWeight: 600, marginTop: 10 }}>{aiError}</p>}
    </section>
  </div>;
}
