from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.api.deps import require_admin
from app.db.session import get_db
from app.etl.inspection import WorkbookInspectionError
from app.etl.service import build_workbook_preview
from app.models.etl import Dataset, DatasetImport, ImportBlock, ImportValidationIssue
from app.schemas.etl import (
    DatasetPreviewResponse,
    DatasetResponse,
    EtlOverviewResponse,
    ImportConfirmationResponse,
    ImportStatusResponse,
    QualityIssueListResponse,
)
from app.tasks import process_dataset_import_task

router = APIRouter(tags=["datasets"])
settings = get_settings()
UPLOAD_CHUNK_SIZE = 1024 * 1024

QUALITY_SUMMARY_MESSAGES = {
    "UNKNOWN_REFERENCE": "Hay valores que apuntan a elementos inexistentes en sus catálogos.",
    "SOURCE_FORMULA": "Se importaron valores calculados que provenían de fórmulas de Excel.",
    "UNEXPECTED_ROW_COUNT": "Hay tablas con un volumen distinto a la muestra corta; el volumen real está permitido.",
    "OPTIONAL_COLUMN_DEFAULTED": "Se completó una columna opcional con su valor predeterminado.",
    "DUPLICATE_FILE_HASH": "El mismo contenido de archivo ya había sido cargado anteriormente.",
    "PROBABILITY_NORMALIZED": "Las probabilidades fueron ajustadas proporcionalmente para que sumen 1.",
}


def _get_import_or_404(db: Session, import_id: UUID) -> DatasetImport:
    dataset_import = db.get(DatasetImport, import_id)
    if dataset_import is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No existe la importación solicitada.")
    return dataset_import


def _dataset_overview(dataset: Dataset, dataset_import: DatasetImport) -> dict:
    normalized_counts = dataset_import.source_metadata.get("normalized_table_counts", {})
    return {
        "id": dataset.id,
        "source_import_id": dataset.source_import_id,
        "original_filename": dataset_import.original_filename,
        "version": dataset.version,
        "is_active": dataset.is_active,
        "source_rows": dataset_import.progress_rows,
        "normalized_rows": sum(normalized_counts.values()),
        "table_count": dataset_import.source_metadata.get("table_count", len(normalized_counts)),
        "created_at": dataset.created_at,
    }


async def _store_upload(file: UploadFile) -> tuple[UUID, Path, str, int, str]:
    original_filename = Path(file.filename or "dataset.xlsx").name
    if Path(original_filename).suffix.lower() != ".xlsx":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Solo se aceptan archivos .xlsx.")

    import_id = uuid4()
    import_directory = settings.import_storage_dir / str(import_id)
    destination = import_directory / "source.xlsx"
    digest = hashlib.sha256()
    total_bytes = 0
    try:
        import_directory.mkdir(parents=True, exist_ok=False)
        with destination.open("wb") as output:
            while chunk := await file.read(UPLOAD_CHUNK_SIZE):
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="El archivo supera el tamaño máximo permitido para importación.",
                    )
                digest.update(chunk)
                output.write(chunk)
    except HTTPException:
        destination.unlink(missing_ok=True)
        import_directory.rmdir()
        raise
    finally:
        await file.close()

    if total_bytes == 0:
        destination.unlink(missing_ok=True)
        import_directory.rmdir()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El archivo está vacío.")

    return import_id, destination, original_filename, total_bytes, digest.hexdigest()


def _remove_stored_upload(destination: Path) -> None:
    destination.unlink(missing_ok=True)
    try:
        destination.parent.rmdir()
    except OSError:
        pass


@router.post("/datasets/preview", dependencies=[Depends(require_admin)], response_model=DatasetPreviewResponse, status_code=status.HTTP_201_CREATED)
async def preview_dataset_import(file: UploadFile = File(...), db: Session = Depends(get_db)) -> DatasetPreviewResponse:
    import_id, destination, original_filename, total_bytes, sha256 = await _store_upload(file)
    try:
        preview = build_workbook_preview(destination)
    except WorkbookInspectionError as error:
        _remove_stored_upload(destination)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    except Exception:
        _remove_stored_upload(destination)
        raise

    duplicate_rows = db.execute(
        select(DatasetImport, Dataset)
        .join(Dataset, Dataset.source_import_id == DatasetImport.id)
        .where(DatasetImport.sha256 == sha256, DatasetImport.status == "succeeded")
        .order_by(Dataset.is_active.desc(), DatasetImport.created_at.desc())
    ).all()
    duplicates = [
        {
            "import_id": str(previous_import.id),
            "dataset_id": str(dataset.id),
            "status": previous_import.status,
            "is_active": dataset.is_active,
            "created_at": previous_import.created_at.isoformat(),
        }
        for previous_import, dataset in duplicate_rows
    ]
    preview["is_duplicate"] = bool(duplicates)
    preview["duplicates"] = duplicates

    dataset_import = DatasetImport(
        id=import_id,
        original_filename=original_filename,
        stored_path=str(destination.resolve()),
        sha256=sha256,
        file_size_bytes=total_bytes,
        status="awaiting_confirmation",
        phase="previewed",
        source_metadata=preview,
    )
    db.add(dataset_import)
    db.commit()

    return DatasetPreviewResponse(import_id=dataset_import.id, original_filename=original_filename, file_size_bytes=total_bytes, **preview)


@router.post("/dataset-imports/{import_id}/confirm", dependencies=[Depends(require_admin)], response_model=ImportConfirmationResponse, status_code=status.HTTP_202_ACCEPTED)
def confirm_dataset_import(
    import_id: UUID,
    force_duplicate: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> ImportConfirmationResponse:
    dataset_import = _get_import_or_404(db, import_id)
    if dataset_import.status != "awaiting_confirmation":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Esta previsualización ya fue confirmada, procesada o no está disponible.")
    if dataset_import.source_metadata.get("is_duplicate") and not force_duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El archivo ya fue importado. Confirma explícitamente force_duplicate=true para crear otra versión.",
        )
    dataset_import.status = "queued"
    dataset_import.phase = "queued"
    db.commit()
    try:
        process_dataset_import_task.delay(str(import_id))
    except Exception as error:
        dataset_import.status = "failed"
        dataset_import.phase = "failed"
        dataset_import.error_code = "QUEUE_UNAVAILABLE"
        dataset_import.error_message = "No se pudo encolar la importación."
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="No se pudo encolar la importación.") from error

    return ImportConfirmationResponse(
        import_id=import_id,
        status="queued",
        status_url=f"/api/v1/dataset-imports/{import_id}",
    )


@router.get("/dataset-imports/{import_id}", response_model=ImportStatusResponse)
def get_dataset_import(import_id: UUID, db: Session = Depends(get_db)) -> DatasetImport:
    return _get_import_or_404(db, import_id)


@router.get("/dataset-imports/{import_id}/quality", response_model=QualityIssueListResponse)
def get_import_quality(
    import_id: UUID,
    severity: str | None = Query(default=None, pattern="^(info|warning|fatal)$"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> QualityIssueListResponse:
    _get_import_or_404(db, import_id)
    statement = select(ImportValidationIssue).options(selectinload(ImportValidationIssue.block)).where(ImportValidationIssue.import_id == import_id)
    count_statement = select(func.count()).select_from(ImportValidationIssue).where(ImportValidationIssue.import_id == import_id)
    if severity:
        statement = statement.where(ImportValidationIssue.severity == severity)
        count_statement = count_statement.where(ImportValidationIssue.severity == severity)
    issues = list(db.scalars(statement.order_by(ImportValidationIssue.created_at, ImportValidationIssue.id).offset(offset).limit(limit)))
    severity_counts = dict(
        db.execute(
            select(ImportValidationIssue.severity, func.count())
            .where(ImportValidationIssue.import_id == import_id)
            .group_by(ImportValidationIssue.severity)
        ).all()
    )
    summary_rows = db.execute(
        select(
            ImportValidationIssue.severity,
            ImportValidationIssue.rule_code,
            ImportValidationIssue.message,
            ImportValidationIssue.raw_value,
            ImportValidationIssue.source_column,
            ImportBlock.sheet_name,
            ImportBlock.source_table_name,
            func.count().label("issue_count"),
            func.min(ImportValidationIssue.source_row).label("first_source_row"),
            func.max(ImportValidationIssue.source_row).label("last_source_row"),
        )
        .outerjoin(ImportBlock, ImportBlock.id == ImportValidationIssue.block_id)
        .where(ImportValidationIssue.import_id == import_id)
        .group_by(
            ImportValidationIssue.severity,
            ImportValidationIssue.rule_code,
            ImportValidationIssue.message,
            ImportValidationIssue.raw_value,
            ImportValidationIssue.source_column,
            ImportBlock.sheet_name,
            ImportBlock.source_table_name,
        )
    ).all()
    summary_by_rule: dict[tuple[str, str], dict] = {}
    for row in summary_rows:
        key = (row.severity, row.rule_code)
        group = summary_by_rule.setdefault(
            key,
            {
                "severity": row.severity,
                "rule_code": row.rule_code,
                "message": QUALITY_SUMMARY_MESSAGES.get(row.rule_code, row.message),
                "count": 0,
                "breakdown": [],
            },
        )
        group["count"] += row.issue_count
        group["breakdown"].append(
            {
                "sheet_name": row.sheet_name,
                "source_table_name": row.source_table_name,
                "source_column": row.source_column,
                "raw_value": row.raw_value,
                "message": row.message,
                "count": row.issue_count,
                "first_source_row": row.first_source_row,
                "last_source_row": row.last_source_row,
            }
        )
    severity_order = {"fatal": 0, "warning": 1, "info": 2}
    summary = sorted(
        summary_by_rule.values(),
        key=lambda group: (severity_order.get(group["severity"], 3), -group["count"], group["rule_code"]),
    )
    for group in summary:
        group["breakdown"].sort(key=lambda item: (-item["count"], item["source_table_name"] or item["message"]))
    return QualityIssueListResponse(
        total=db.scalar(count_statement) or 0,
        fatal_count=severity_counts.get("fatal", 0),
        warning_count=severity_counts.get("warning", 0),
        info_count=severity_counts.get("info", 0),
        summary=summary,
        items=issues,
    )


@router.get("/etl/overview", response_model=EtlOverviewResponse)
def get_etl_overview(
    limit: int = Query(default=8, ge=1, le=25),
    db: Session = Depends(get_db),
) -> EtlOverviewResponse:
    dataset_rows = db.execute(
        select(Dataset, DatasetImport)
        .join(DatasetImport, DatasetImport.id == Dataset.source_import_id)
        .order_by(Dataset.created_at.desc())
    ).all()
    datasets = [_dataset_overview(dataset, dataset_import) for dataset, dataset_import in dataset_rows]

    recent_imports = list(
        db.scalars(select(DatasetImport).order_by(DatasetImport.created_at.desc()).limit(limit))
    )
    import_ids = [dataset_import.id for dataset_import in recent_imports]
    issue_counts: dict[UUID, dict[str, int]] = {
        import_id: {"fatal": 0, "warning": 0, "info": 0} for import_id in import_ids
    }
    if import_ids:
        for import_id, severity, count in db.execute(
            select(ImportValidationIssue.import_id, ImportValidationIssue.severity, func.count())
            .where(ImportValidationIssue.import_id.in_(import_ids))
            .group_by(ImportValidationIssue.import_id, ImportValidationIssue.severity)
        ):
            issue_counts[import_id][severity] = count

    dataset_by_import = {dataset.source_import_id: dataset for dataset, _ in dataset_rows}
    import_items = []
    for dataset_import in recent_imports:
        dataset = dataset_by_import.get(dataset_import.id)
        counts = issue_counts[dataset_import.id]
        import_items.append(
            {
                "id": dataset_import.id,
                "original_filename": dataset_import.original_filename,
                "status": dataset_import.status,
                "phase": dataset_import.phase,
                "progress_rows": dataset_import.progress_rows,
                "file_size_bytes": dataset_import.file_size_bytes,
                "fatal_count": counts["fatal"],
                "warning_count": counts["warning"],
                "info_count": counts["info"],
                "dataset_id": dataset.id if dataset else None,
                "dataset_is_active": dataset.is_active if dataset else False,
                "created_at": dataset_import.created_at,
                "finished_at": dataset_import.finished_at,
            }
        )

    return EtlOverviewResponse(
        active_dataset=next((dataset for dataset in datasets if dataset["is_active"]), None),
        datasets=datasets,
        recent_imports=import_items,
    )


@router.get("/datasets", response_model=list[DatasetResponse])
def list_datasets(db: Session = Depends(get_db)) -> list[Dataset]:
    return list(db.scalars(select(Dataset).order_by(Dataset.created_at.desc())))


@router.post("/datasets/{dataset_id}/activate", dependencies=[Depends(require_admin)], response_model=DatasetResponse)
def activate_dataset(dataset_id: UUID, db: Session = Depends(get_db)) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No existe el dataset solicitado.")
    db.execute(update(Dataset).values(is_active=False))
    dataset.is_active = True
    db.commit()
    db.refresh(dataset)
    return dataset
