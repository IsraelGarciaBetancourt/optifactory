"use client";

import { ModuleGuide } from "./ModuleGuide";

import { authenticatedFetch } from "../lib/api";
import { useAuth } from "../lib/auth-context";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity, AlertTriangle, CheckCircle2, ChevronRight, Clock3, Database,
  FileSpreadsheet, History, RefreshCw, ShieldCheck, UploadCloud,
} from "lucide-react";

import type {
  DatasetPreview, EtlDataset, EtlOverview, ImportStatus, QualityIssue,
  QualityReport, QualitySummary,
} from "../lib/etl-types";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

const statusText: Record<string, string> = {
  awaiting_confirmation: "Pendiente de confirmación",
  queued: "En cola",
  running: "Procesando",
  succeeded: "Completada",
  failed: "Con errores",
};

function formatDate(value: string | null | undefined) {
  if (!value) return "Sin fecha";
  return new Date(value).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

export function EtlModule() {
  const canEdit = useAuth().user?.role === "admin";
  const [overview, setOverview] = useState<EtlOverview | null>(null);
  const [isLoadingOverview, setIsLoadingOverview] = useState(true);
  const [overviewFeedback, setOverviewFeedback] = useState<string | null>(null);
  const [activatingDatasetId, setActivatingDatasetId] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<DatasetPreview | null>(null);
  const [selectedTable, setSelectedTable] = useState(0);
  const [isPreviewing, setIsPreviewing] = useState(false);
  const [isConfirming, setIsConfirming] = useState(false);
  const [isQueued, setIsQueued] = useState(false);
  const [jobStatus, setJobStatus] = useState<ImportStatus | null>(null);
  const [qualityIssues, setQualityIssues] = useState<QualityIssue[]>([]);
  const [qualityTotal, setQualityTotal] = useState(0);
  const [qualityCounts, setQualityCounts] = useState({ fatal: 0, warning: 0, info: 0 });
  const [qualitySummary, setQualitySummary] = useState<QualitySummary[]>([]);
  const [showQualityExamples, setShowQualityExamples] = useState(false);
  const [forceDuplicate, setForceDuplicate] = useState(false);
  const [isActivatingExisting, setIsActivatingExisting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const loadOverview = useCallback(async () => {
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/etl/overview?limit=8`, { cache: "no-store" });
      if (!response.ok) throw new Error("No se pudo obtener el estado del ETL.");
      setOverview(await response.json() as EtlOverview);
      setOverviewFeedback(null);
    } catch (error) {
      setOverviewFeedback(error instanceof Error ? error.message : "No se pudo obtener el estado del ETL.");
    } finally {
      setIsLoadingOverview(false);
    }
  }, []);

  useEffect(() => { loadOverview(); }, [loadOverview]);

  const previewTable = preview?.tables[selectedTable];
  const progressRows = jobStatus?.progress_rows ?? 0;
  const progressPercent = preview ? Math.min(100, Math.round((progressRows / Math.max(preview.total_rows, 1)) * 100)) : 0;
  const statusLabel = jobStatus?.status === "succeeded" ? "Carga completada" : jobStatus?.status === "failed" ? "Carga con errores" : jobStatus?.status === "running" ? "Procesando archivo" : "Esperando al worker";
  const phaseLabel = jobStatus?.status === "failed" ? "Validación detenida por errores de calidad" : jobStatus?.phase === "inspecting" ? "Inspeccionando estructura XLSX" : jobStatus?.phase === "extracting" ? "Extrayendo y transformando filas" : jobStatus?.phase === "validating" ? "Validando referencias y reglas" : jobStatus?.phase === "materializing" ? "Cargando tablas normalizadas en PostgreSQL" : jobStatus?.phase === "completed" ? "Dataset disponible" : "En cola de procesamiento";

  useEffect(() => {
    if (!isQueued || !preview?.import_id) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      try {
        const response = await authenticatedFetch(`${apiBaseUrl}/dataset-imports/${preview.import_id}`);
        if (!response.ok) throw new Error("No se pudo consultar el estado de la importación.");
        const nextStatus = await response.json() as ImportStatus;
        if (cancelled) return;
        setJobStatus(nextStatus);
        if (nextStatus.status === "queued" || nextStatus.status === "running") {
          timer = setTimeout(poll, 1300);
        } else {
          const qualityResponse = await authenticatedFetch(`${apiBaseUrl}/dataset-imports/${preview.import_id}/quality?limit=100`);
          if (qualityResponse.ok && !cancelled) {
            const quality = await qualityResponse.json() as QualityReport;
            setQualityIssues(quality.items);
            setQualityTotal(quality.total);
            setQualityCounts({ fatal: quality.fatal_count, warning: quality.warning_count, info: quality.info_count });
            setQualitySummary(quality.summary);
          }
          loadOverview();
        }
      } catch {
        if (!cancelled) timer = setTimeout(poll, 2500);
      }
    };
    poll();
    return () => { cancelled = true; if (timer) clearTimeout(timer); };
  }, [isQueued, preview?.import_id, loadOverview]);

  const resetImportView = () => {
    setPreview(null);
    setFeedback(null);
    setIsQueued(false);
    setJobStatus(null);
    setQualityIssues([]);
    setQualityTotal(0);
    setQualityCounts({ fatal: 0, warning: 0, info: 0 });
    setQualitySummary([]);
    setShowQualityExamples(false);
    setForceDuplicate(false);
  };

  const previewFile = async () => {
    if (!file) return;
    setIsPreviewing(true);
    setFeedback(null);
    const formData = new FormData();
    formData.append("file", file);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/datasets/preview`, { method: "POST", body: formData });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo analizar el archivo.");
      resetImportView();
      setPreview(payload as DatasetPreview);
      setSelectedTable(0);
      setFeedback("Previsualización lista. Revisa las tablas antes de confirmar la carga.");
      loadOverview();
    } catch (error) {
      setPreview(null);
      setFeedback(error instanceof Error ? error.message : "No se pudo analizar el archivo.");
    } finally {
      setIsPreviewing(false);
    }
  };

  const confirmImport = async () => {
    if (!preview?.can_confirm) return;
    setIsConfirming(true);
    setFeedback(null);
    try {
      const forceQuery = forceDuplicate ? "?force_duplicate=true" : "";
      const response = await authenticatedFetch(`${apiBaseUrl}/dataset-imports/${preview.import_id}/confirm${forceQuery}`, { method: "POST" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo encolar la carga.");
      setIsQueued(true);
      setJobStatus({ status: "queued", phase: "queued", progress_rows: 0, error_message: null });
      setFeedback("Carga confirmada y enviada al worker.");
      loadOverview();
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : "No se pudo encolar la carga.");
    } finally {
      setIsConfirming(false);
    }
  };

  const activateDataset = async (dataset: EtlDataset) => {
    if (dataset.is_active) return;
    setActivatingDatasetId(dataset.id);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/datasets/${dataset.id}/activate`, { method: "POST" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo activar el dataset.");
      await loadOverview();
      setOverviewFeedback(`Dataset ${dataset.original_filename} activado correctamente.`);
    } catch (error) {
      setOverviewFeedback(error instanceof Error ? error.message : "No se pudo activar el dataset.");
    } finally {
      setActivatingDatasetId(null);
    }
  };

  const useExistingDataset = async () => {
    const existing = preview?.duplicates.find((item) => item.is_active) ?? preview?.duplicates[0];
    if (!existing) return;
    if (existing.is_active) { setFeedback("El dataset de este archivo ya está activo."); return; }
    setIsActivatingExisting(true);
    try {
      const response = await authenticatedFetch(`${apiBaseUrl}/datasets/${existing.dataset_id}/activate`, { method: "POST" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "No se pudo activar el dataset existente.");
      setFeedback("Se activó la versión existente. No se creó una copia.");
      loadOverview();
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : "No se pudo activar el dataset existente.");
    } finally {
      setIsActivatingExisting(false);
    }
  };

  const activeDataset = overview?.active_dataset;
  const lastImport = overview?.recent_imports[0];

  return <div className="module-view etl-module-view">
    {!canEdit && <section className="data-caveat"><div><strong>Acceso de consulta</strong><p>Solo un administrador puede importar o activar datasets.</p></div></section>}
    <section className="module-hero">
      <div className="module-hero-copy"><p className="eyebrow">Módulo 01</p><div className="module-title-row"><span><ShieldCheck size={23} /></span><h1>Carga y revisión de datos</h1></div><p>Carga tu Excel, revisa posibles errores y elige la versión que utilizará el sistema.</p></div>
      <span className="module-status available"><span className="connection-dot" />Operativo</span>
    </section>
    <ModuleGuide moduleId="etl" />

    <section className="etl-metric-grid" aria-label="Estado del ETL">
      <article><span>Archivo activo</span><strong>{isLoadingOverview ? "…" : activeDataset?.original_filename ?? "Sin dataset"}</strong><small>{activeDataset ? `${activeDataset.source_rows.toLocaleString("es-PE")} filas de origen` : "Importa una versión válida"}</small></article>
      <article><span>Tablas preparadas</span><strong>{activeDataset?.table_count ?? 0}</strong><small>{activeDataset ? `${activeDataset.normalized_rows.toLocaleString("es-PE")} registros listos para usar` : "PostgreSQL"}</small></article>
      <article><span>Versiones disponibles</span><strong>{overview?.datasets.length ?? 0}</strong><small>Solo importaciones exitosas</small></article>
      <article><span>Última carga</span><strong className={`metric-status ${lastImport?.status ?? "empty"}`}>{lastImport ? statusText[lastImport.status] ?? lastImport.status : "Sin actividad"}</strong><small>{lastImport ? formatDate(lastImport.created_at) : "Aún no hay importaciones"}</small></article>
    </section>

    {overviewFeedback && <p className={`feedback ${overviewFeedback.includes("correctamente") ? "success" : "error"}`}><AlertTriangle size={16} />{overviewFeedback}</p>}

    <section className="etl-management-grid">
      <article className="etl-admin-card dataset-admin-card">
        <div className="section-heading"><div><p className="eyebrow">Datos de trabajo</p><h2>Archivos y versiones disponibles</h2></div><Database size={20} /></div>
        {overview?.datasets.length ? <div className="dataset-version-list">{overview.datasets.map((dataset) => <div className={`dataset-version ${dataset.is_active ? "active" : ""}`} key={dataset.id}>
          <span className="dataset-version-icon"><Database size={17} /></span>
          <div><strong>{dataset.original_filename}</strong><small>{dataset.source_rows.toLocaleString("es-PE")} filas · {dataset.table_count} tablas · {formatDate(dataset.created_at)}</small><code>{dataset.id.slice(0, 8)}…</code></div>
          {dataset.is_active ? <span className="active-dataset-badge"><CheckCircle2 size={13} />Activo</span> : <button type="button" onClick={() => activateDataset(dataset)} disabled={!canEdit || activatingDatasetId === dataset.id}>{activatingDatasetId === dataset.id ? "Activando…" : "Activar"}</button>}
        </div>)}</div> : <div className="admin-empty"><Database size={22} /><span><strong>No hay datasets válidos</strong><small>Una importación exitosa aparecerá aquí.</small></span></div>}
      </article>

      <article className="etl-admin-card import-history-card">
        <div className="section-heading"><div><p className="eyebrow">Trazabilidad</p><h2>Últimas cargas</h2></div><button className="refresh-button" type="button" onClick={loadOverview} aria-label="Actualizar historial"><RefreshCw size={17} /></button></div>
        {overview?.recent_imports.length ? <div className="import-history-list">{overview.recent_imports.map((item) => <div className="import-history-row" key={item.id}>
          <span className={`import-status-dot ${item.status}`} />
          <div><strong>{item.original_filename}</strong><small>{formatDate(item.created_at)} · {item.progress_rows.toLocaleString("es-PE")} filas</small></div>
          <span className={`import-status-badge ${item.status}`}>{statusText[item.status] ?? item.status}</span>
          <small className="import-issues">{item.fatal_count > 0 ? `${item.fatal_count} errores` : item.warning_count > 0 ? `${item.warning_count} advertencias` : item.status === "succeeded" ? "Sin errores" : "Pendiente"}</small>
        </div>)}</div> : <div className="admin-empty"><History size={22} /><span><strong>Sin cargas recientes</strong><small>Los intentos de importación aparecerán aquí.</small></span></div>}
      </article>
    </section>

    <section className="content-grid etl-workflow-grid">
      <article className="focus-card etl-focus-card">
        <div className="section-heading"><div className="heading-icon"><UploadCloud size={22} /></div><div><p className="eyebrow">Nueva versión</p><h2>Importar archivo Excel</h2></div><span className="module-code">XLSX</span></div>
        <p>Primero revisa una muestra del archivo. Después podrás confirmar la carga o corregirlo antes de continuar.</p>
        <div className="etl-stepper" aria-label="Pasos del proceso ETL"><div className="etl-step current"><span>1</span><strong>Seleccionar</strong><small>Archivo Excel</small></div><div className={`step-line ${preview ? "done" : ""}`} /><div className={`etl-step ${preview ? "current" : ""} ${isQueued ? "done" : ""}`}><span>{isQueued ? <CheckCircle2 size={15} /> : "2"}</span><strong>Revisar</strong><small>Tablas y filas</small></div><div className={`step-line ${isQueued ? "done" : ""}`} /><div className={`etl-step ${isQueued ? "current" : ""}`}><span>{jobStatus?.status === "succeeded" ? <CheckCircle2 size={15} /> : "3"}</span><strong>Cargar</strong><small>Datos guardados</small></div></div>
        <label className="upload-label" htmlFor="dataset-file">Archivo de origen <small>Solo XLSX · máximo 300 MB</small></label>
        <div className="etl-uploader">
          <input id="dataset-file" aria-label="Archivo Excel para importar" ref={fileInput} type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={(event) => { setFile(event.target.files?.[0] ?? null); resetImportView(); }} className="visually-hidden" />
          <button className="file-select" type="button" disabled={!canEdit} onClick={() => fileInput.current?.click()}><FileSpreadsheet size={18} /><span>{file ? file.name : "Selecciona un archivo .xlsx"}</span></button>
          <button className="primary-action" type="button" onClick={previewFile} disabled={!canEdit || !file || isPreviewing}>{isPreviewing ? "Analizando…" : "Analizar archivo"}<ChevronRight size={17} /></button>
        </div>
      </article>

      <article className="process-card">
        <div className="section-heading"><div><p className="eyebrow">Proceso controlado</p><h2>Avance de la carga</h2></div><span className={`ready-badge ${isQueued ? "working" : ""}`}>{isQueued ? statusLabel : "Listo"}</span></div>
        <ol className="process-list">
          <li className={preview ? "process-done" : "process-active"}><span>1</span><div><strong>Previsualización</strong><small>Revisión del formato y una muestra</small></div>{preview ? <CheckCircle2 size={17} /> : <ShieldCheck size={17} />}</li>
          <li className={isQueued ? "process-active" : ""}><span>2</span><div><strong>Revisión y preparación</strong><small>Comprobación de los datos</small></div>{isQueued ? <Activity size={17} /> : <Clock3 size={17} />}</li>
          <li className={jobStatus?.status === "succeeded" ? "process-done" : ""}><span>3</span><div><strong>Datos disponibles</strong><small>Datos guardados con su versión</small></div>{jobStatus?.status === "succeeded" ? <CheckCircle2 size={17} /> : <Database size={17} />}</li>
        </ol>
      </article>
    </section>

    <section className="preview-section" aria-live="polite">
      <div className="section-heading"><div><p className="eyebrow">Revisión antes de cargar</p><h2>Contenido detectado</h2></div><Database size={21} /></div>
      {!preview ? <div className="preview-empty"><UploadCloud size={28} /><div><strong>Aún no hay un archivo analizado</strong><p>Selecciona un Excel arriba para revisar exactamente qué tablas y datos se guardarían.</p></div></div> : <>
        <div className="preview-summary"><span><strong>{preview.table_count}</strong> tablas</span><span><strong>{preview.total_rows.toLocaleString("es-PE")}</strong> filas</span><span><strong>{preview.formula_cell_count.toLocaleString("es-PE")}</strong> fórmulas</span><span>Destino: <code>PostgreSQL relacional</code></span></div>
        {preview.is_duplicate && <div className="duplicate-alert"><div className="duplicate-icon"><AlertTriangle size={21} /></div><div className="duplicate-copy"><strong>Este dataset ya fue importado correctamente</strong><p>Hay {preview.duplicates.length} versión{preview.duplicates.length === 1 ? "" : "es"} reutilizable{preview.duplicates.length === 1 ? "" : "s"} con el mismo contenido.</p><div className="duplicate-details"><span>Dataset: <code>{preview.duplicates[0].dataset_id.slice(0, 8)}…</code></span><span>{preview.duplicates[0].is_active ? "Versión activa" : "Versión inactiva"}</span><span>{formatDate(preview.duplicates[0].created_at)}</span></div></div><button className="reuse-button" type="button" onClick={useExistingDataset} disabled={!canEdit || isActivatingExisting}>{isActivatingExisting ? "Activando…" : preview.duplicates[0].is_active ? "Ya está activo" : "Activar versión"}</button></div>}
        {feedback && <p className={`feedback ${preview.can_confirm || isQueued ? "success" : "error"}`}>{preview.can_confirm || isQueued ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}{feedback}</p>}
        {preview.issues.length > 0 && <div className="preview-issues">{preview.issues.slice(0, 5).map((issue, index) => <p key={`${issue.message}-${index}`} className={issue.severity}><AlertTriangle size={15} />{issue.message}</p>)}</div>}
        <div className="preview-workspace"><div className="preview-table-list" role="group" aria-label="Tablas detectadas">{preview.tables.map((table, index) => <button type="button" aria-pressed={selectedTable === index} className={selectedTable === index ? "selected" : ""} onClick={() => setSelectedTable(index)} key={table.source_table_name}><span>{table.sheet_name}</span><strong>{table.source_table_name}</strong><small>{table.row_count.toLocaleString("es-PE")} filas</small></button>)}</div>{previewTable && <div className="data-preview"><div className="data-preview-header"><div><p className="eyebrow">Tabla lógica: {previewTable.source_table_name}</p><h3>Destino de los datos: <code>{previewTable.physical_target_table}</code></h3></div><span>{previewTable.range}</span></div><div className="column-types">{previewTable.columns.map((column) => <span key={column.name}><strong>{column.name}</strong><small>{column.logical_type}</small></span>)}</div><div className="table-scroll"><table><thead><tr>{previewTable.columns.map((column) => <th scope="col" key={column.name}>{column.name}</th>)}</tr></thead><tbody>{previewTable.sample_rows.map((row, rowIndex) => <tr key={String(row._source_row ?? rowIndex)}>{previewTable.columns.map((column) => <td key={column.name}>{row[column.name] === null ? <em>Error</em> : String(row[column.name] ?? "")}</td>)}</tr>)}</tbody></table></div></div>}</div>
        {preview.is_duplicate && !isQueued && <label className="force-duplicate"><input type="checkbox" checked={forceDuplicate} onChange={(event) => setForceDuplicate(event.target.checked)} /><span><strong>Crear otra versión de todos modos</strong><small>Se guardará una copia completa e inactiva.</small></span></label>}
        <div className="confirm-row"><p>{isQueued ? "La carga ya fue enviada al worker." : preview.is_duplicate && !forceDuplicate ? "Usa la versión existente o autoriza una copia nueva." : "Confirma cuando la previsualización sea correcta."}</p><button className="confirm-button" type="button" disabled={!canEdit || !preview.can_confirm || isConfirming || isQueued || (preview.is_duplicate && !forceDuplicate)} onClick={confirmImport}>{isQueued ? "Carga enviada" : isConfirming ? "Enviando…" : preview.is_duplicate ? "Crear nueva versión" : "Confirmar y cargar"}<ChevronRight size={17} /></button></div>
      </>}
      {!preview && feedback && <p className="feedback error"><AlertTriangle size={16} />{feedback}</p>}
    </section>

    {isQueued && <section className={`import-progress-card ${jobStatus?.status === "failed" ? "has-error" : jobStatus?.status === "succeeded" ? "is-complete" : ""}`} aria-live="polite">
      <div className="progress-header"><div className="progress-title"><div className="progress-icon">{jobStatus?.status === "succeeded" ? <CheckCircle2 size={21} /> : jobStatus?.status === "failed" ? <AlertTriangle size={21} /> : <Activity size={21} />}</div><div><p className="eyebrow">Procesamiento en segundo plano</p><h2>{statusLabel}</h2><p>{phaseLabel}</p></div></div><span className="progress-percent">{progressPercent}%</span></div>
      <div className="progress-track"><span style={{ width: `${Math.max(progressPercent, jobStatus?.status === "running" ? 3 : 0)}%` }} /></div>
      <div className="progress-meta"><span><strong>{progressRows.toLocaleString("es-PE")}</strong> de {preview?.total_rows.toLocaleString("es-PE")} filas procesadas</span><span className="worker-state"><span className="connection-dot" />Celery · Redis · PostgreSQL</span></div>
      <div className="processing-stages"><div className={jobStatus?.phase === "inspecting" ? "active" : ["extracting", "validating", "materializing", "completed"].includes(jobStatus?.phase ?? "") ? "done" : ""}><ShieldCheck size={16} /><span>Inspección</span></div><div className={jobStatus?.phase === "extracting" ? "active" : ["validating", "materializing", "completed"].includes(jobStatus?.phase ?? "") ? "done" : ""}><Activity size={16} /><span>Extracción</span></div><div className={jobStatus?.phase === "validating" ? "active" : ["materializing", "completed"].includes(jobStatus?.phase ?? "") ? "done" : ""}><ShieldCheck size={16} /><span>Validación</span></div><div className={jobStatus?.phase === "materializing" ? "active" : jobStatus?.phase === "completed" ? "done" : ""}><Database size={16} /><span>PostgreSQL</span></div></div>
      {jobStatus?.status === "failed" && <p className="feedback error"><AlertTriangle size={16} />{jobStatus.error_message ?? "La importación terminó con errores."}</p>}
      {jobStatus?.status === "succeeded" && <p className="feedback success"><CheckCircle2 size={16} />Dataset cargado correctamente. Puedes activarlo desde la lista de versiones.</p>}
      {(jobStatus?.status === "succeeded" || jobStatus?.status === "failed") && <div className="quality-report"><div className="quality-header"><div><p className="eyebrow">Reporte final</p><h3>Calidad de la importación</h3></div><div className="quality-counters"><span className="fatal"><strong>{qualityCounts.fatal}</strong> errores</span><span className="warning"><strong>{qualityCounts.warning}</strong> advertencias</span><span className="info"><strong>{qualityCounts.info}</strong> informativos</span></div></div>
        {qualityTotal === 0 ? <div className="quality-clean"><CheckCircle2 size={18} /><span><strong>Sin incidencias</strong><small>El archivo superó todas las reglas.</small></span></div> : <><div className="quality-summary-intro"><ShieldCheck size={18} /><div><strong>{qualityTotal.toLocaleString("es-PE")} incidencias resumidas en {qualitySummary.length} causas</strong><p>Los casos repetidos están consolidados por regla, tabla y valor.</p></div></div><div className="quality-summary-list">{qualitySummary.map((summary) => <article className={`quality-summary-card ${summary.severity}`} key={`${summary.severity}-${summary.rule_code}`}><div className="quality-summary-head"><span className="severity-label">{summary.severity === "fatal" ? "Error" : summary.severity === "warning" ? "Advertencia" : "Información"}</span><span className="quality-summary-count"><strong>{summary.count.toLocaleString("es-PE")}</strong> {summary.count === 1 ? "caso" : "casos"}</span></div><h4>{summary.message}</h4><code>{summary.rule_code}</code><div className="quality-breakdown">{summary.breakdown.slice(0, 6).map((item, index) => <div key={`${summary.rule_code}-${item.source_table_name ?? item.message}-${item.raw_value ?? "none"}-${index}`}><span><strong>{item.source_table_name ?? "Validación general"}</strong><small>{item.sheet_name && `${item.sheet_name} · `}{item.source_column ?? item.message}</small>{item.raw_value && <small>Valor detectado: <code>{item.raw_value}</code></small>}</span><b>{item.count.toLocaleString("es-PE")}</b></div>)}</div>{summary.breakdown.length > 6 && <p className="quality-breakdown-more">+ {summary.breakdown.length - 6} grupos adicionales</p>}</article>)}</div><button className="quality-examples-toggle" type="button" onClick={() => setShowQualityExamples((current) => !current)}>{showQualityExamples ? "Ocultar ejemplos" : `Ver hasta ${qualityIssues.length} ejemplos`}<ChevronRight size={15} /></button>{showQualityExamples && <><div className="quality-list">{qualityIssues.map((issue) => <article className={`quality-item ${issue.severity}`} key={issue.id}><span className="severity-label">{issue.severity === "fatal" ? "Error" : issue.severity === "warning" ? "Advertencia" : "Información"}</span><div><strong>{issue.message}</strong><p>{issue.sheet_name && `${issue.sheet_name} · `}{issue.source_table_name ?? "Validación general"}{issue.source_row && ` · fila ${issue.source_row}`}{issue.source_column && ` · ${issue.source_column}`}</p><code>{issue.rule_code}</code></div></article>)}</div>{qualityTotal > qualityIssues.length && <p className="quality-more">Mostrando {qualityIssues.length} ejemplos de {qualityTotal.toLocaleString("es-PE")} incidencias.</p>}</>}</>}
      </div>}
    </section>}
  </div>;
}
