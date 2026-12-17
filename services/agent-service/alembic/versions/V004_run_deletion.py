"""Hide deleted run history while retaining budget accounting."""
from alembic import op
import sqlalchemy as sa

revision = "V004"
down_revision = "V003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("runs", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("runs", "deleted_at")
