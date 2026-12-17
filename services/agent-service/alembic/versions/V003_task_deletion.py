"""Hide deleted tasks while retaining run usage for budget accounting."""
from alembic import op
import sqlalchemy as sa

revision = "V003"
down_revision = "V002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("tasks", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("tasks", "deleted_at")
