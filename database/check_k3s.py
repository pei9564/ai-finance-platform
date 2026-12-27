"""Compare unversioned K3s PostgreSQL with the ten-table baseline, read-only."""
import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent / "migrations"
query = f"""
BEGIN READ ONLY;
SET LOCAL statement_timeout = '15s';
SET LOCAL search_path = public, pg_catalog;
SELECT to_regclass('public.alembic_version') IS NOT NULL;
SELECT row_to_json(snapshot) FROM (
{(root / 'catalog.sql').read_text()}
) AS snapshot(kind, object_name, detail, definition, flags);
ROLLBACK;
"""
cmd = ["sudo", "k3s", "kubectl", "-n", "finance", "exec", "-i", "postgres-0", "--",
       "sh", "-c", 'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"']
if __name__ == "__main__":
    lines = subprocess.check_output(cmd, input=query, text=True).splitlines()
    if lines[0] != "f":
        sys.exit("Version table exists. Inspect Alembic history separately.")
    actual = sorted("|".join(map(str, json.loads(line).values())) for line in lines[1:])
    expected = json.loads((root / "base.json").read_text())
    if actual != expected:
        for label, rows in [("missing", set(expected)-set(actual)), ("extra", set(actual)-set(expected))]:
            for row in sorted(rows):
                print(label, *row.split("|")[:2])
        sys.exit("STOP: schema differs")
    print("PASS: unversioned public schema matches 0001. No changes made.")
