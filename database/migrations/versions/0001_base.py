"""Create or recognize the original ten platform tables."""
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    if op.get_context().config.attributes["initial"] is None:
        sql = Path(__file__).parents[1] / "base.sql"
        op.get_bind().exec_driver_sql(sql.read_text())


def downgrade():
    raise RuntimeError("Restore a verified backup instead of dropping tables")
