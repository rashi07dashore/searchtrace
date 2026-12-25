"""Add required citations to reproduction cases."""

import sqlalchemy as sa
from alembic import op
from searchtrace_api.db import JsonColumn

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "reproduction_cases",
        sa.Column("required_citations", JsonColumn, nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    with op.batch_alter_table("reproduction_cases") as batch:
        batch.drop_column("required_citations")
