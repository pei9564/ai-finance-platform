"""Online PostgreSQL migrations. Use libpq PG* variables, never log the URL."""
import json
import os
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine

ROOT = Path(__file__).parent
LOCK = 73628102  # Also used by the former STT migrator.
HISTORY = {"0001": "base", "0002": "extensions"}
STT = {
    "schema.sql": "cfa3fbc1b2e52572c4af1592bab5029637c6d3089744ce18573ba34bd1f20a9c",
    "001_library_indexes.sql": "2f056d11f2f7c4164174c1ce8a199df63b7cb1eec19e72107fdd4c2f85ff974c",
    "002_worker_heartbeats.sql": "6842f06619a6f9d0daa5c940690633955403a90aa3962f2e7b00928591acec3a",
}


def inspect_schema(conn):
    rows = conn.exec_driver_sql((ROOT / "catalog.sql").read_text())
    actual = sorted("|".join(map(str, row)) for row in rows)
    for revision, name in HISTORY.items():
        if actual == json.loads((ROOT / (name + ".json")).read_text()):
            if revision == "0002":
                records = conn.exec_driver_sql("SELECT name, checksum FROM public.stt_schema_migrations")
                if dict(records.all()) != STT:
                    raise RuntimeError("Unexpected STT migration history")
            return revision
    if actual:
        raise RuntimeError("Unknown public schema; compare catalog.sql with frozen baselines")
    return None


def validate_invocation():
    if context.is_offline_mode() or not all(os.getenv(k) for k in ("PGHOST", "PGDATABASE", "PGUSER")):
        raise RuntimeError("Online migrations require PGHOST, PGDATABASE and PGUSER")

    if getattr(getattr(context.config.cmd_opts, "cmd", [None])[0], "__name__", "") == "stamp":
        raise RuntimeError("Do not stamp; use upgrade head")


def lock_schema(conn):
    conn.exec_driver_sql("SET LOCAL search_path = public, pg_catalog")
    conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    if not conn.exec_driver_sql(f"SELECT pg_try_advisory_xact_lock({LOCK})").scalar_one():
        raise RuntimeError("Another migration is running")


def migrate(conn):
    context.configure(connection=conn, version_table_schema="public")
    migration = context.get_context()
    current = migration.get_current_revision()
    initial = inspect_schema(conn)
    if current and current != initial:
        raise RuntimeError("Alembic revision does not match public schema")
    context.config.attributes["initial"] = initial
    context.run_migrations()
    final = migration.get_current_revision()
    if final and inspect_schema(conn) != final:
        raise RuntimeError("Schema validation failed; rolling back")
    print(f"Schema {initial or 'empty'}, Alembic {current} -> {final}")


validate_invocation()
with create_engine("postgresql+psycopg://", hide_parameters=True).begin() as connection:
    lock_schema(connection)
    migrate(connection)
