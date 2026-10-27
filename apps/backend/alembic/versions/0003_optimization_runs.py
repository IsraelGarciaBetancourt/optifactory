"""Create durable optimization runs and plan result tables."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0003_optimization_runs"
down_revision = "0002_normalized_domain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "optimization_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("dataset_id", sa.Uuid(), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scenario", sa.Integer(), nullable=False),
        sa.Column("contract_code", sa.String(64), nullable=False),
        sa.Column("flexibility", sa.Numeric(20, 10), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("phase", sa.String(64), nullable=False, server_default="queued"),
        sa.Column("celery_task_id", sa.String(255), nullable=True),
        sa.Column("solver_name", sa.String(64), nullable=False, server_default="HiGHS"),
        sa.Column("solver_version", sa.String(64), nullable=True),
        sa.Column("solver_status", sa.String(64), nullable=True),
        sa.Column("objective_value", sa.Numeric(28, 8), nullable=True),
        sa.Column("input_snapshot", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("result_summary", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_optimization_runs_dataset_id", "optimization_runs", ["dataset_id"])
    op.create_index("ix_optimization_runs_status", "optimization_runs", ["status"])
    op.create_index("ix_optimization_runs_dataset_created", "optimization_runs", ["dataset_id", "created_at"])

    op.create_table(
        "optimization_product_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_code", sa.String(64), nullable=False),
        sa.Column("period", sa.Integer(), nullable=False),
        sa.Column("production", sa.Numeric(28, 8), nullable=False),
        sa.Column("contract_demand", sa.Numeric(28, 8), nullable=False),
        sa.Column("non_contract_sales", sa.Numeric(28, 8), nullable=False),
        sa.Column("ending_inventory", sa.Numeric(28, 8), nullable=False),
        sa.Column("contract_revenue", sa.Numeric(28, 8), nullable=False),
        sa.Column("non_contract_revenue", sa.Numeric(28, 8), nullable=False),
        sa.Column("product_cost", sa.Numeric(28, 8), nullable=False),
        sa.Column("holding_cost", sa.Numeric(28, 8), nullable=False),
        sa.UniqueConstraint("run_id", "product_code", "period", name="uq_optimization_product_period"),
    )
    op.create_index("ix_optimization_product_plans_run_id", "optimization_product_plans", ["run_id"])

    op.create_table(
        "optimization_machine_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("machine_code", sa.String(64), nullable=False),
        sa.Column("period", sa.Integer(), nullable=False),
        sa.Column("regular_capacity", sa.Numeric(28, 8), nullable=False),
        sa.Column("overtime_capacity", sa.Numeric(28, 8), nullable=False),
        sa.Column("regular_used", sa.Numeric(28, 8), nullable=False),
        sa.Column("overtime_used", sa.Numeric(28, 8), nullable=False),
        sa.Column("utilization_pct", sa.Numeric(20, 8), nullable=False),
        sa.Column("machine_cost", sa.Numeric(28, 8), nullable=False),
        sa.UniqueConstraint("run_id", "machine_code", "period", name="uq_optimization_machine_period"),
    )
    op.create_index("ix_optimization_machine_plans_run_id", "optimization_machine_plans", ["run_id"])

    op.create_table(
        "optimization_market_sales",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("optimization_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_code", sa.String(64), nullable=False),
        sa.Column("market_code", sa.String(64), nullable=False),
        sa.Column("period", sa.Integer(), nullable=False),
        sa.Column("available_demand", sa.Numeric(28, 8), nullable=False),
        sa.Column("accepted_sales", sa.Numeric(28, 8), nullable=False),
        sa.Column("unit_price", sa.Numeric(28, 8), nullable=False),
        sa.Column("revenue", sa.Numeric(28, 8), nullable=False),
        sa.UniqueConstraint("run_id", "product_code", "market_code", "period", name="uq_optimization_market_sale"),
    )
    op.create_index("ix_optimization_market_sales_run_id", "optimization_market_sales", ["run_id"])


def downgrade() -> None:
    op.drop_table("optimization_market_sales")
    op.drop_table("optimization_machine_plans")
    op.drop_table("optimization_product_plans")
    op.drop_table("optimization_runs")
