"use client";

import { useEffect, useRef, useState } from "react";
import { RotateCcw, Send, Sparkles, X } from "lucide-react";
import { authenticatedFetch } from "../lib/api";

const api = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

type CuyMessage = {
  role: "user" | "assistant";
  content: string;
  highlights?: string[];
};

const defaultSuggestions = [
  "¿De qué trata este software y qué módulos tiene?",
  "¿De qué va el negocio, qué variables usamos y cómo se optimiza?",
  "Analiza el Excel activo completo",
  "¿Por qué maximizar margen y no minimizar costos?",
];

function renderFormattedLine(line: string, key: number) {
  const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return (
    <p key={key} style={{ margin: "3px 0", lineHeight: 1.45 }}>
      {parts.map((part, idx) => {
        if (part.startsWith("**") && part.endsWith("**")) {
          return <strong key={idx}>{part.slice(2, -2)}</strong>;
        }
        if (part.startsWith("`") && part.endsWith("`")) {
          return <code key={idx} className="cuy-inline-code">{part.slice(1, -1)}</code>;
        }
        return <span key={idx}>{part}</span>;
      })}
    </p>
  );
}

export function CuyAssistantWidget({ activeModule }: { activeModule: string }) {
  const [open, setOpen] = useState(false);
  const [showTeaser, setShowTeaser] = useState(true);
  const [datasetFilename, setDatasetFilename] = useState<string | null>(null);
  const [engineBadge, setEngineBadge] = useState<string>("RAG · Software + Excel");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>(defaultSuggestions);
  const [messages, setMessages] = useState<CuyMessage[]>([
    {
      role: "assistant",
      content:
        "¡Hola! Soy **Kusky**. Pregúntame sobre el **Excel activo** (incluso si subes uno nuevo en ETL), resultados del **MILP**, **Investigación Operativa 1** o cualquier módulo de OptiFactory.",
      highlights: ["Excel en vivo", "Teoría IO-1", "MILP · Estocástico · 3D"],
    },
  ]);

  const scrollRef = useRef<HTMLDivElement>(null);
  const launcherVideoRef = useRef<HTMLVideoElement>(null);
  const headerVideoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    void launcherVideoRef.current?.play().catch(() => {});
    if (open) {
      void headerVideoRef.current?.play().catch(() => {});
      authenticatedFetch(`${api}/settings/assistant`, { cache: "no-store" })
        .then((res) => (res.ok ? res.json() : null))
        .then((data) => {
          if (!data) return;
          if (data.active_engine === "gemini-rag") {
            setEngineBadge(`Gemini (${data.gemini_model ?? "2.5-flash"}) + RAG`);
          } else if (data.active_engine === "openrouter-rag") {
            setEngineBadge("OpenRouter + RAG");
          } else {
            setEngineBadge("RAG Local (sin clave Gemini)");
          }
        })
        .catch(() => {});
    }
  }, [open]);

  useEffect(() => {
    if (open && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, open, busy]);

  async function sendQuestion(rawText?: string) {
    const text = (rawText ?? input).trim();
    if (!text || busy) return;

    const nextMessages: CuyMessage[] = [...messages, { role: "user", content: text }];
    setMessages(nextMessages);
    if (!rawText) setInput("");
    setBusy(true);
    setError("");

    try {
      const response = await authenticatedFetch(`${api}/production-optimization/cuy-chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: text,
          active_module: activeModule,
          history: nextMessages.slice(-8).map((m) => ({ role: m.role, content: m.content.slice(0, 3500) })),
        }),
      });
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(typeof payload.detail === "string" ? payload.detail : "No se pudo consultar a Kusky.");
      }
      if (payload.dataset_filename) {
        setDatasetFilename(String(payload.dataset_filename));
      }
      if (payload.engine === "gemini-rag") {
        setEngineBadge("Gemini + RAG");
      } else if (payload.engine === "openrouter-rag") {
        setEngineBadge("OpenRouter + RAG");
      } else if (payload.engine === "local-rag") {
        setEngineBadge("RAG Local");
      }
      setMessages((curr) => [
        ...curr,
        {
          role: "assistant",
          content: String(payload.answer ?? ""),
          highlights: Array.isArray(payload.highlights) ? payload.highlights : undefined,
        },
      ]);
      if (Array.isArray(payload.suggested_questions) && payload.suggested_questions.length > 0) {
        setSuggestions(payload.suggested_questions);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error de conexión con el asistente.");
    } finally {
      setBusy(false);
    }
  }

  function clearConversation() {
    setMessages([
      {
        role: "assistant",
        content: "Conversación reiniciada. Sigo conectado en vivo al Excel activo y al plan optimizado. ¿En qué te ayudo?",
        highlights: datasetFilename ? [`Excel: ${datasetFilename}`] : undefined,
      },
    ]);
    setSuggestions(defaultSuggestions);
    setError("");
  }

  return (
    <div className="cuy-widget-root">
      {open && (
        <section className="cuy-chat-panel" aria-label="Chat Kusky · Asistente IO">
          <header className="cuy-chat-header">
            <div className="cuy-chat-brand">
              <div className="cuy-avatar-square">
                <video
                  ref={headerVideoRef}
                  src="/media/cuy-assistant.mp4"
                  autoPlay
                  loop
                  muted
                  playsInline
                  preload="auto"
                />
              </div>
              <div>
                <strong>Kusky · Asistente IO</strong>
                <span className="cuy-dataset-badge">
                  <Sparkles size={11} /> {engineBadge}{datasetFilename ? ` · ${datasetFilename}` : ""}
                </span>
              </div>
            </div>
            <div className="cuy-header-actions">
              <button type="button" onClick={clearConversation} title="Nueva conversación" aria-label="Limpiar chat">
                <RotateCcw size={15} />
              </button>
              <button type="button" onClick={() => setOpen(false)} title="Cerrar chat" aria-label="Cerrar chat">
                <X size={17} />
              </button>
            </div>
          </header>

          <div ref={scrollRef} className="cuy-chat-messages">
            {messages.map((msg, idx) => (
              <div key={idx} className={`cuy-msg ${msg.role}`}>
                <div className="cuy-msg-bubble">
                  {msg.content.split("\n").map((line, lIdx) =>
                    line.trim() ? renderFormattedLine(line, lIdx) : <div key={lIdx} style={{ height: 5 }} />,
                  )}
                  {msg.highlights && msg.highlights.length > 0 && (
                    <div className="cuy-highlights">
                      {msg.highlights.map((chip) => (
                        <span key={chip}>{chip}</span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {busy && (
              <div className="cuy-msg assistant">
                <div className="cuy-msg-bubble" style={{ opacity: 0.8 }}>
                  Kusky está pensando y analizando los datos…
                </div>
              </div>
            )}
            {error && (
              <p className="cuy-chat-error" role="alert">
                {error}
              </p>
            )}
          </div>

          <div className="cuy-suggestions">
            {suggestions.slice(0, 4).map((q) => (
              <button key={q} type="button" disabled={busy} onClick={() => void sendQuestion(q)}>
                {q}
              </button>
            ))}
          </div>

          <form
            className="cuy-chat-form"
            onSubmit={(e) => {
              e.preventDefault();
              void sendQuestion();
            }}
          >
            <textarea
              rows={2}
              value={input}
              placeholder="Pregunta sobre un Excel, una máquina, un producto o IO-1…"
              disabled={busy}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void sendQuestion();
                }
              }}
            />
            <button type="submit" disabled={busy || !input.trim()} aria-label="Enviar pregunta">
              <Send size={16} />
            </button>
          </form>
        </section>
      )}

      {!open && showTeaser && (
        <div className="cuy-teaser">
          <button
            type="button"
            className="cuy-teaser-text"
            onClick={() => {
              setOpen(true);
              setShowTeaser(false);
            }}
          >
            ¡Hola! Soy Kusky · ¿Dudas del modelo, tu Excel o IO-1?
          </button>
          <button
            type="button"
            className="cuy-teaser-close"
            onClick={() => setShowTeaser(false)}
            aria-label="Ocultar aviso"
          >
            <X size={12} />
          </button>
        </div>
      )}

      <button
        type="button"
        className={`cuy-launcher-btn${open ? " is-open" : ""}`}
        onClick={() => {
          setOpen((curr) => !curr);
          setShowTeaser(false);
        }}
        aria-label={open ? "Cerrar Kusky" : "Abrir asistente Kusky"}
        title="Kusky · Asistente IO"
      >
        <video
          ref={launcherVideoRef}
          src="/media/cuy-assistant.mp4"
          autoPlay
          loop
          muted
          playsInline
          preload="auto"
        />
      </button>
    </div>
  );
}
