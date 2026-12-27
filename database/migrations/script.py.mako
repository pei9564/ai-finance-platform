"""${message}"""
from alembic import op

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}


def upgrade():
    raise NotImplementedError


def downgrade():
    raise RuntimeError("Restore a verified backup")
