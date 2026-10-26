import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

JSONType = JSON().with_variant(JSONB, "postgresql")


class DatasetImport(Base):
    __tablename__ = "dataset_imports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    phase: Mapped[str] = mapped_column(String(64), default="queued")
    progress_rows: Mapped[int] = mapped_column(Integer, default=0)
    contract_version: Mapped[str] = mapped_column(String(64), default="cable_dataset_v1")
    source_metadata: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    blocks: Mapped[list["ImportBlock"]] = relationship(back_populates="dataset_import", cascade="all, delete-orphan")
    issues: Mapped[list["ImportValidationIssue"]] = relationship(back_populates="dataset_import", cascade="all, delete-orphan")
    records: Mapped[list["DatasetRecord"]] = relationship(back_populates="dataset_import", cascade="all, delete-orphan")
    dataset: Mapped["Dataset | None"] = relationship(back_populates="source_import", uselist=False)


class ImportBlock(Base):
    __tablename__ = "import_blocks"
    __table_args__ = (UniqueConstraint("import_id", "source_table_name", name="uq_import_blocks_table"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_imports.id", ondelete="CASCADE"), index=True)
    sheet_name: Mapped[str] = mapped_column(String(128))
    source_table_name: Mapped[str] = mapped_column(String(128))
    source_range: Mapped[str] = mapped_column(String(64))
    rows_declared: Mapped[int] = mapped_column(Integer, default=0)
    rows_extracted: Mapped[int] = mapped_column(Integer, default=0)
    rows_valid: Mapped[int] = mapped_column(Integer, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    column_profile: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    dataset_import: Mapped[DatasetImport] = relationship(back_populates="blocks")
    issues: Mapped[list["ImportValidationIssue"]] = relationship(back_populates="block")


class ImportValidationIssue(Base):
    __tablename__ = "import_validation_issues"
    __table_args__ = (Index("ix_import_issues_import_severity", "import_id", "severity"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_imports.id", ondelete="CASCADE"), index=True)
    block_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_blocks.id", ondelete="CASCADE"), nullable=True)
    severity: Mapped[str] = mapped_column(String(16), index=True)
    rule_code: Mapped[str] = mapped_column(String(64), index=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_column: Mapped[str | None] = mapped_column(String(128), nullable=True)
    raw_value: Mapped[str | None] = mapped_column(String(500), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    dataset_import: Mapped[DatasetImport] = relationship(back_populates="issues")
    block: Mapped[ImportBlock | None] = relationship(back_populates="issues")

    @property
    def source_table_name(self) -> str | None:
        return self.block.source_table_name if self.block else None

    @property
    def sheet_name(self) -> str | None:
        return self.block.sheet_name if self.block else None


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    source_import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_imports.id", ondelete="RESTRICT"), unique=True)
    version: Mapped[str] = mapped_column(String(64), default="cable_dataset_v1")
    is_active: Mapped[bool] = mapped_column(default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    source_import: Mapped[DatasetImport] = relationship(back_populates="dataset")
    records: Mapped[list["DatasetRecord"]] = relationship(back_populates="dataset")


class DatasetRecord(Base):
    __tablename__ = "dataset_records"
    __table_args__ = (
        UniqueConstraint("import_id", "source_table_name", "source_row", name="uq_dataset_records_source_row"),
        Index("ix_dataset_records_dataset_table", "dataset_id", "source_table_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    import_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_imports.id", ondelete="CASCADE"), index=True)
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=True)
    source_table_name: Mapped[str] = mapped_column(String(128), index=True)
    source_row: Mapped[int] = mapped_column(Integer)
    natural_key: Mapped[str] = mapped_column(String(1024))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType)
    formula_columns: Mapped[list[str]] = mapped_column(JSONType, default=list)

    dataset_import: Mapped[DatasetImport] = relationship(back_populates="records")
    dataset: Mapped[Dataset | None] = relationship(back_populates="records")
