"use client";

import { useState } from "react";
import { authenticatedFetch } from "../lib/api";
import { columnLabel, displayValue, evidenceSummary, label, type Evidence } from "../lib/assistant-display";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";
const suggestions = ["¿Qué productos y máquinas hay en el dataset?", "¿Qué máquinas tienen mayor utilización en el plan?", "Explícame el margen y sus costos."];
type Message = { role: "user" | "assistant"; content: string; evidence?: Evidence[] };

function EvidenceCard({ item }: { item: Evidence }) {
  const [expanded, setExpanded] = useState(false);
  const summary = evidenceSummary(item);
  const isSummary = ["optimization_summary", "optimization_context"].includes(item.source) && item.rows.length > 0;
  const preferred = ["modeled_margin", "total_revenue", "total_cost", "product_cost", "regular_machine_cost", "overtime_machine_cost", "holding_cost"];
  const summaryEntries = isSummary ? Object.entries(item.rows[0]).filter(([, value]) => value != null).sort(([a], [b]) => (preferred.indexOf(a) < 0 ? 999 : preferred.indexOf(a)) - (preferred.indexOf(b) < 0 ? 999 : preferred.indexOf(b))) : [];
  const rows = expanded ? item.rows : item.rows.slice(0, 5);
  const columns = Object.keys(item.rows[0] ?? {});
  const filters = Object.entries(item.filters ?? {});
  return <div className="assistant-evidence">
    <div className="assistant-evidence-heading"><div><span className="assistant-evidence-kicker">{item.scope}</span><h3>{label(item.source)}</h3></div><span className="assistant-evidence-badge">Datos consultados</span></div>
    {summary && <p className="assistant-evidence-summary">{summary}</p>}
    {item.note && <p>{item.note}</p>}
    {!item.note && item.rows.length === 0 && <p>No hay registros para esta consulta.</p>}
    {item.aggregation?.operation === "avg" && !summary && <p className="assistant-evidence-caption">El promedio es aritmético y se calcula con los registros consultados.</p>}
    {filters.length > 0 && <p className="assistant-evidence-caption">Filtros: {filters.map(([key, value]) => `${label(key)}: ${displayValue(value, key)}`).join(" · ")}</p>}
    {isSummary && <div className="assistant-evidence-scroll"><table><thead><tr><th scope="col">Indicador</th><th scope="col">Resultado</th></tr></thead><tbody>{(expanded ? summaryEntries : summaryEntries.slice(0, 7)).map(([key, value]) => <tr key={key}><td>{label(key)}</td><td title={String(value)}>{displayValue(value, key, item)}</td></tr>)}</tbody></table></div>}
    {!isSummary && item.rows.length > 0 && <div className="assistant-evidence-scroll"><table><thead><tr>{columns.map((column) => <th scope="col" key={column}>{columnLabel(column, item)}</th>)}</tr></thead><tbody>{rows.map((row, rowIndex) => <tr key={rowIndex}>{columns.map((column) => <td key={column} title={row[column] == null ? undefined : String(row[column])}>{displayValue(row[column], column, item)}</td>)}</tr>)}</tbody></table></div>}
    {(isSummary ? summaryEntries.length > 7 : item.rows.length > 5) && <button className="assistant-evidence-toggle" type="button" onClick={() => setExpanded(!expanded)}>{expanded ? "Mostrar menos" : isSummary ? "Ver todos los indicadores" : `Ver los ${item.rows.length} registros`}</button>}
    {item.truncated && <p className="assistant-evidence-caption">Hay más resultados. Acota la pregunta para consultarlos.</p>}
    <details className="assistant-evidence-details"><summary>Detalles de la consulta</summary><p>Fuente: {label(item.source)} · {item.scope}</p>{item.dataset_filename && <p>Dataset: {item.dataset_filename}</p>}{item.dataset_id && <p>Versión de datos: {item.dataset_id}</p>}{item.run_id && <p>Ejecución: {item.run_id}</p>}{item.order_by && <p>Orden: {columnLabel(item.order_by, item)} ({item.direction === "desc" ? "de mayor a menor" : "de menor a mayor"})</p>}<p>Los resultados de optimización son valores del plan modelado.</p></details>
  </div>;
}

export function ScenarioAssistant({ datasetId, runId, canAsk }: { datasetId: string; runId?: string; canAsk: boolean }) {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function ask(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    setBusy(true); setError("");
    try {
      const response = await authenticatedFetch(`${api}/production-optimization/assistant/ask`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text, dataset_id: datasetId, run_id: runId || null, history: messages.slice(-8).map((message) => ({ role: message.role, content: message.content.slice(0, 4000) })) }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "No se pudo responder la pregunta.");
      setMessages((current) => [...current, { role: "user", content: text }, { role: "assistant", content: payload.answer, evidence: payload.evidence }]);
      setQuestion("");
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo responder la pregunta."); }
    finally { setBusy(false); }
  }

  return <section className="scenario-assistant">
    <p className="eyebrow">Conversa con tus datos</p><h2>¿Qué te gustaría saber?</h2>
    <p>Pregunta sobre el dataset activo{runId ? " y el plan seleccionado" : ". Selecciona un plan para consultar sus resultados"}. Puedes hacer preguntas de seguimiento sobre la fábrica y sus operaciones.</p>
    <details className="assistant-data-help"><summary>Cómo se usan tus datos</summary><p className="scenario-assistant-note">OpenRouter recibe tu pregunta, las preguntas recientes y el catálogo de campos. Las cifras se consultan directamente en el servidor y se muestran con su fuente. Revisa que la consulta corresponda a lo que preguntaste.</p></details>
    {!canAsk && <p>Solo un administrador puede enviar consultas al asistente.</p>}
    <div className="scenario-suggestions-heading">Prueba con una pregunta</div><div className="scenario-suggestions">{suggestions.map((item) => <button key={item} type="button" disabled={!canAsk || busy} onClick={() => setQuestion(item)}>{item}</button>)}</div>
    {messages.length > 0 && <div className="assistant-conversation" aria-live="polite" aria-label="Conversación">{messages.map((message, index) => <div className={`assistant-message ${message.role}`} key={index}><strong>{message.role === "user" ? "Tú" : "Asistente"}</strong><p>{message.content}</p>{message.evidence?.map((item, evidenceIndex) => <EvidenceCard item={item} key={evidenceIndex} />)}</div>)}</div>}
    <form onSubmit={ask}><label htmlFor="scenario-question">Tu pregunta</label><textarea required name="question" id="scenario-question" maxLength={2000} rows={3} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Escribe una pregunta sobre tus datos…" disabled={!canAsk || busy} /><div className="assistant-actions"><button type="submit" disabled={!canAsk || busy}>{busy ? "Consultando…" : "Enviar pregunta"}</button>{messages.length > 0 && <button type="button" className="assistant-clear" disabled={busy} onClick={() => { setMessages([]); setError(""); }}>Nueva conversación</button>}</div></form>
    {busy && <p role="status">Consultando el contexto seleccionado…</p>}
    {error && <p role="alert" className="scenario-assistant-error">{error}</p>}
  </section>;
}
