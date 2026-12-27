"""Unify reading and worker schemas, preserving existing legacy records."""
from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    if op.get_context().config.attributes["initial"] != revision:
        sql = Path(__file__).parents[1] / "extensions.sql"
        op.get_bind().exec_driver_sql(sql.read_text())


def downgrade():
    raise RuntimeError("Restore a verified backup instead of dropping tables")
