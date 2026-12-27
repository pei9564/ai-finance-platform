# PostgreSQL 15 and Alembic

**English** · [繁體中文](README.zh-TW.md)

Scraper and STT share one migration history. Flux runs the schema Job first. Both services require `0002` at startup. When adding a revision, update both compatibility checks and release them together. Use `legacy_10.sql` only for upgrade tests.

[Flux deployment order](../k8s/gitops/README.md) · [Backup and recovery](../docs/backup-and-restore.md)

## Read-only checks for unversioned databases

For databases already at `0002`, inspect `make flux-status` and the migration Job. For an unversioned database, run `python3 database/check_k3s.py` from the repository root on the K3s host. It reads the catalog on `finance/postgres-0` through `sudo k3s kubectl`. PASS means the public schema matches `0001`. Investigate differences manually. Never stamp over a mismatch.

## Isolated tests

Use Python 3.12 and a dedicated PostgreSQL 15 instance. From `database/`, run `python -m pip install -r requirements.txt`. Set `PGHOST`, `PGDATABASE` and `PGUSER`. Supply credentials through `PGPASSFILE` or a Secret. Run `python -m unittest discover -v` with a role that has `CREATEDB`. Cleanup drops only randomly named test databases.

On an isolated restored copy, run `alembic upgrade head` twice. Compare counts, contents, sequences and `jobs.transcript_id` against the backup. The upgrade does not merge business data.

- `0001` creates the first ten tables or records the revision when the baseline already matches.
- `0002` adds reading and STT structures, indexes and migration history. Existing 19-table databases must match the schema and three STT checksums. Original timestamps are preserved. Fresh databases record equivalent DDL checksums.
- `migrations/catalog.sql` targets PG15 and excludes functions and privileges. Stop on version mismatch, schema drift or advisory lock contention. Avoid destructive downgrades.
- Generate sorted catalog JSON on a clean copy. Update `HISTORY` in `env.py` and version checks while keeping previous baselines. Never replace expected schemas with production output.

## Before release

Take a fresh backup and rehearse the upgrade on an isolated restore. Check Flux dependencies and Job status. After a failed transaction, verify the rolled-back revision. To recover after commit, restore to a separate instance and validate it before switching over.
