"""Integration tests create and drop only randomly named disposable databases."""
import ast
import os
from pathlib import Path
import subprocess
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent
SERVICES = ROOT.parent / "services"


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.name = "migration_test_" + uuid4().hex
        admin = psycopg.connect(autocommit=True)
        self.addCleanup(admin.close)
        ident = sql.Identifier(self.name)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(ident))
        self.addCleanup(admin.execute, sql.SQL("DROP DATABASE {}").format(ident))
        self.db = psycopg.connect(dbname=self.name, autocommit=True)
        self.addCleanup(self.db.close)

    def run_cli(self, *args, fail=False):
        p = subprocess.run(["alembic", *args], cwd=ROOT, capture_output=True,
                           env={**os.environ, "PGDATABASE": self.name}, text=True)
        self.assertEqual(bool(p.returncode), fail, p.stderr)
        return p.stderr

    def upgrade(self, **kwargs):
        return self.run_cli("upgrade", "head", **kwargs)

    def version(self):
        if self.db.execute("SELECT to_regclass('public.alembic_version')").fetchone()[0]:
            return self.db.execute("SELECT version_num FROM alembic_version").fetchone()[0]

    def test_empty_and_repeat(self):
        self.upgrade()
        self.assertEqual(self.version(), "0002")
        self.db.execute("INSERT INTO tracked_sources VALUES ('a','a','{}')")
        self.upgrade()
        self.assertEqual(self.db.execute("SELECT id FROM tracked_sources").fetchone(), ("a",))
        self.run_cli("downgrade", "base", fail=True)
        self.assertEqual(self.version(), "0002")

    def test_current_services(self):
        scraper = SERVICES / "scraper/src/finance_scraper/storage/db.py"
        ddl = next(ast.literal_eval(n.value) for n in ast.parse(scraper.read_text()).body
                   if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "_SCHEMA")
        self.db.execute(ddl)
        self.db.execute((SERVICES / "stt-worker/app/infrastructure/schema.sql").read_text())
        self.db.execute("INSERT INTO transcripts(topic,text) VALUES ('test','sample')")
        self.db.execute("INSERT INTO jobs(id,type,batch_size,status,transcript_id) "
                        "VALUES ('j','test',1,'done',1)")
        self.upgrade()
        self.assertEqual(self.version(), "0002")
        self.assertEqual(self.db.execute("SELECT text FROM jobs JOIN transcripts "
                         "ON transcript_id=transcripts.id").fetchone(), ("sample",))
        self.assertEqual(self.db.execute("SELECT nextval('transcripts_id_seq')").fetchone(), (2,))

    def test_legacy(self):
        for name in ("base", "extensions"):
            self.db.execute((ROOT / f"migrations/{name}.sql").read_text())
        self.db.execute("INSERT INTO stt_workers(id) VALUES ('existing')")
        self.upgrade()
        self.assertEqual(self.db.execute("SELECT id FROM stt_workers").fetchone(), ("existing",))
        self.db.execute("UPDATE stt_schema_migrations SET checksum='changed'")
        self.assertIn("Unexpected STT", self.upgrade(fail=True))

    def test_unknown_and_stamp(self):
        self.db.execute("CREATE TABLE unrelated (x integer)")
        self.assertIn("Unknown public schema", self.upgrade(fail=True))
        self.run_cli("stamp", "head", fail=True)
        self.assertIsNone(self.version())

    def test_lock_and_drift(self):
        with self.db.transaction():
            self.db.execute("SELECT pg_advisory_xact_lock(73628102)")
            self.assertIn("Another migration", self.upgrade(fail=True))
        self.upgrade()
        self.db.execute("DROP INDEX jobs_created_at_idx")
        self.assertIn("Unknown public schema", self.upgrade(fail=True))
