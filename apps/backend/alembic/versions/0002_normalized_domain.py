"""Create normalized, dataset-versioned optimization tables."""

from alembic import op

from app.models.domain import DOMAIN_TABLES

revision = "0002_normalized_domain"
down_revision = "0001_etl_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    for table in DOMAIN_TABLES:
        table.create(bind=bind, checkfirst=False)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(DOMAIN_TABLES):
        table.drop(bind=bind, checkfirst=False)
