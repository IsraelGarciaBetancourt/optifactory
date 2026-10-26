from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ImportCreatedResponse(BaseModel):
    import_id: UUID
    status: str
    status_url: str


class PreviewColumnResponse(BaseModel):
    name: str
    logical_type: str


class PreviewTableResponse(BaseModel):
    sheet_name: str
    source_table_name: str
    physical_target_table: str
    row_count: int
    range: str
    columns: list[PreviewColumnResponse]
    sample_rows: list[dict[str, Any]]


class PreviewIssueResponse(BaseModel):
    severity: str
    message: str


class DuplicateImportResponse(BaseModel):
    import_id: UUID
    dataset_id: UUID
    status: str
    is_active: bool
    created_at: datetime


class DatasetPreviewResponse(BaseModel):
    import_id: UUID
    original_filename: str
    file_size_bytes: int
    sheets: list[str]
    table_count: int
    total_rows: int
    formula_cell_count: int
    tables: list[PreviewTableResponse]
    issues: list[PreviewIssueResponse]
    can_confirm: bool
    is_duplicate: bool
    duplicates: list[DuplicateImportResponse]


class ImportConfirmationResponse(BaseModel):
    import_id: UUID
    status: str
    status_url: str


class ImportStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    original_filename: str
    file_size_bytes: int
    status: str
    phase: str
    progress_rows: int
    contract_version: str
    source_metadata: dict[str, Any]
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class QualityIssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    severity: str
    rule_code: str
    source_row: int | None
    source_column: str | None
    source_table_name: str | None
    sheet_name: str | None
    raw_value: str | None
    message: str
    details: dict[str, Any]


class QualityIssueSummaryBreakdownResponse(BaseModel):
    sheet_name: str | None
    source_table_name: str | None
    source_column: str | None
    raw_value: str | None
    message: str
    count: int
    first_source_row: int | None
    last_source_row: int | None


class QualityIssueSummaryResponse(BaseModel):
    severity: str
    rule_code: str
    message: str
    count: int
    breakdown: list[QualityIssueSummaryBreakdownResponse]


class QualityIssueListResponse(BaseModel):
    total: int
    fatal_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    summary: list[QualityIssueSummaryResponse] = []
    items: list[QualityIssueResponse]


class DatasetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_import_id: UUID
    version: str
    is_active: bool
    created_at: datetime


class EtlDatasetOverviewResponse(BaseModel):
    id: UUID
    source_import_id: UUID
    original_filename: str
    version: str
    is_active: bool
    source_rows: int
    normalized_rows: int
    table_count: int
    created_at: datetime


class EtlImportOverviewResponse(BaseModel):
    id: UUID
    original_filename: str
    status: str
    phase: str
    progress_rows: int
    file_size_bytes: int
    fatal_count: int
    warning_count: int
    info_count: int
    dataset_id: UUID | None
    dataset_is_active: bool
    created_at: datetime
    finished_at: datetime | None


class EtlOverviewResponse(BaseModel):
    active_dataset: EtlDatasetOverviewResponse | None
    datasets: list[EtlDatasetOverviewResponse]
    recent_imports: list[EtlImportOverviewResponse]
