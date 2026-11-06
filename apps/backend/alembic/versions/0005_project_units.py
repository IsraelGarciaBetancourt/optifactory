"""Store project unit assumptions without modifying source data."""
from alembic import op
import sqlalchemy as sa

revision = "0005_project_units"
down_revision = "0004_users_table"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("project_units", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("time_unit", sa.String(24), nullable=False),
                    sa.Column("quantity_unit", sa.String(24), nullable=False),
                    sa.CheckConstraint("id = 1", name="ck_project_units_singleton"))


def downgrade() -> None:
    op.drop_table("project_units")
