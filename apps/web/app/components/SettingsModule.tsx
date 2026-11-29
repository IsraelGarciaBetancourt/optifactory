"use client";

import { useEffect, useState } from "react";
import { KeyRound, Settings2, Sparkles } from "lucide-react";
import { authenticatedFetch } from "../lib/api";
import { useAuth } from "../lib/auth-context";
import { projectUnits, quantityLabels, timeLabels } from "../lib/project-units";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

type AssistantConfigStatus = {
  openrouter_configured: boolean;
  openrouter_model: string;
  active_engine: "openrouter-rag" | "local-rag";
};

export function SettingsModule() {
  const { user } = useAuth();
  const [aiStatus, setAiStatus] = useState<AssistantConfigStatus | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiMessage, setAiMessage] = useState("");
  const [aiError, setAiError] = useState("");

  useEffect(() => {
    let alive = true;
    authenticatedFetch(`${api}/settings/assistant`, { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error("No se pudo consultar la configuración de IA.");
        return response.json() as Promise<AssistantConfigStatus>;
      })
      .then((data) => { if (alive) setAiStatus(data); })
      .catch(() => { if (alive) setAiError("No se pudo consultar la configuración de IA."); });
    return () => { alive = false; };
  }, []);

  async function testConnection() {
    setAiBusy(true);
    setAiError("");
    setAiMessage("");
    try {
      const response = await authenticatedFetch(`${api}/settings/assistant/test`, { method: "POST" });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.detail || "No se pudo probar la conexión.");
      setAiMessage(String(data.detail));
    } catch (error) {
      setAiError(error instanceof Error ? error.message : "No se pudo probar la conexión.");
    } finally {
      setAiBusy(false);
    }
  }

  return (
    <div className="module-view">
      <section className="module-hero">
        <div className="module-hero-copy">
          <p className="eyebrow">Proyecto</p>
          <div className="module-title-row">
            <span>
              <Settings2 size={23} aria-hidden="true" />
            </span>
            <h1>Configuración de unidades e IA</h1>
          </div>
        </div>
      </section>

      <section className="optimization-panel" aria-labelledby="project-units-heading">
        <h2 id="project-units-heading">Unidades del proyecto</h2>
        <dl className="scenario-inputs project-unit-values">
          <div>
            <dt>Moneda</dt>
            <dd>Dólar estadounidense ({projectUnits.currency})</dd>
          </div>
          <div>
            <dt>Demanda, producción, ventas e inventario</dt>
            <dd>{quantityLabels[projectUnits.quantity_unit]} (m)</dd>
          </div>
          <div>
            <dt>Tiempo de proceso y capacidad</dt>
            <dd>{timeLabels[projectUnits.time_unit]} (s)</dd>
          </div>
        </dl>
        <p>
          El plan abarca 12 meses en el caso de referencia. El simulador 3D muestra en horas la duración y la ventana
          operativa del mes seleccionado.
        </p>
      </section>

      <section className="optimization-panel" style={{ marginTop: 18 }} aria-labelledby="kusky-ai-heading">
        <div className="optimization-panel-heading">
          <div>
            <p className="eyebrow">Kusky IA</p>
            <h2 id="kusky-ai-heading"><KeyRound size={18} aria-hidden="true" /> OpenRouter para Kusky</h2>
          </div>
          <span className="delta-pill positive"><Sparkles size={13} aria-hidden="true" /> {aiStatus?.openrouter_configured ? "OpenRouter + RAG" : "RAG local"}</span>
        </div>
        <p>Kusky consulta los datos del proyecto y utiliza el modelo configurado en OpenRouter.</p>
        {aiStatus && <dl className="scenario-inputs project-unit-values">
          <div><dt>Estado de la clave</dt><dd>{aiStatus.openrouter_configured ? "Configurada en el entorno" : "Falta OPENROUTER_API_KEY"}</dd></div>
          <div><dt>Modelo</dt><dd>{aiStatus.openrouter_model}</dd></div>
        </dl>}
        {user?.role === "admin" && <button className="secondary-action" type="button" disabled={aiBusy} onClick={() => void testConnection()}>
          {aiBusy ? "Probando conexión…" : "Probar conexión con OpenRouter"}
        </button>}
        {aiMessage && <p role="status">{aiMessage}</p>}
        {aiError && <p role="alert" style={{ color: "#b91c3c" }}>{aiError}</p>}
      </section>
    </div>
  );
}
