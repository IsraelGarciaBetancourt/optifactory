"""Keep assistant interpretations stable within each dataset and run."""
from alembic import op
import sqlalchemy as sa

revision = "0006_assistant_query_plans"
down_revision = "0005_project_units"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("assistant_query_plans",
                    sa.Column("context_key", sa.String(64), primary_key=True),
                    sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("run_id", sa.Uuid(), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=True),
                    sa.Column("selection", sa.JSON(), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_assistant_query_plans_dataset_id", "assistant_query_plans", ["dataset_id"])


def downgrade() -> None:
    op.drop_table("assistant_query_plans")
