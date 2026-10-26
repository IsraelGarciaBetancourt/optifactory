"""Create ETL audit, staging and dataset tables."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_etl_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dataset_imports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("phase", sa.String(length=64), nullable=False, server_default="queued"),
        sa.Column("progress_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("contract_version", sa.String(length=64), nullable=False, server_default="cable_dataset_v1"),
        sa.Column("source_metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_dataset_imports_sha256", "dataset_imports", ["sha256"])
    op.create_index("ix_dataset_imports_status", "dataset_imports", ["status"])

    op.create_table(
        "import_blocks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("import_id", sa.Uuid(), sa.ForeignKey("dataset_imports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sheet_name", sa.String(length=128), nullable=False),
        sa.Column("source_table_name", sa.String(length=128), nullable=False),
        sa.Column("source_range", sa.String(length=64), nullable=False),
        sa.Column("rows_declared", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_extracted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_valid", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_rejected", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("column_profile", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("import_id", "source_table_name", name="uq_import_blocks_table"),
    )
    op.create_index("ix_import_blocks_import_id", "import_blocks", ["import_id"])

    op.create_table(
        "import_validation_issues",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("import_id", sa.Uuid(), sa.ForeignKey("dataset_imports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_id", sa.Uuid(), sa.ForeignKey("import_blocks.id", ondelete="CASCADE"), nullable=True),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("rule_code", sa.String(length=64), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("source_column", sa.String(length=128), nullable=True),
        sa.Column("raw_value", sa.String(length=500), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_import_validation_issues_import_id", "import_validation_issues", ["import_id"])
    op.create_index("ix_import_issues_import_severity", "import_validation_issues", ["import_id", "severity"])
    op.create_index("ix_import_validation_issues_rule_code", "import_validation_issues", ["rule_code"])

    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_import_id", sa.Uuid(), sa.ForeignKey("dataset_imports.id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("version", sa.String(length=64), nullable=False, server_default="cable_dataset_v1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_datasets_is_active", "datasets", ["is_active"])

    op.create_table(
        "dataset_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("import_id", sa.Uuid(), sa.ForeignKey("dataset_imports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source_table_name", sa.String(length=128), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("natural_key", sa.String(length=1024), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("formula_columns", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.UniqueConstraint("import_id", "source_table_name", "source_row", name="uq_dataset_records_source_row"),
    )
    op.create_index("ix_dataset_records_import_id", "dataset_records", ["import_id"])
    op.create_index("ix_dataset_records_source_table_name", "dataset_records", ["source_table_name"])
    op.create_index("ix_dataset_records_dataset_table", "dataset_records", ["dataset_id", "source_table_name"])


def downgrade() -> None:
    op.drop_table("dataset_records")
    op.drop_table("datasets")
    op.drop_table("import_validation_issues")
    op.drop_table("import_blocks")
    op.drop_table("dataset_imports")
