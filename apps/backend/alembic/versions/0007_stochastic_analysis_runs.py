"""Preserve the dataset coefficients and results of each stochastic analysis."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007_stochastic_analysis_runs"
down_revision = "0006_assistant_query_plans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    document = sa.JSON().with_variant(JSONB(), "postgresql")
    op.create_table(
        "stochastic_analysis_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("input_snapshot", document, nullable=False),
        sa.Column("results", document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_stochastic_analysis_runs_dataset_id", "stochastic_analysis_runs", ["dataset_id"])


def downgrade() -> None:
    op.drop_table("stochastic_analysis_runs")
