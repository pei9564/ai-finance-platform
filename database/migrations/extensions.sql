CREATE TABLE briefing_editions (
  day DATE PRIMARY KEY,
  data JSONB NOT NULL
);
CREATE TABLE briefing_preferences (
  id INTEGER PRIMARY KEY CHECK(id=1),
  data JSONB NOT NULL DEFAULT '{"topics":[],"muted_topics":[]}',
  revision INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE tracking_state (
  key TEXT PRIMARY KEY
);
CREATE TABLE tracked_sources (
  id TEXT PRIMARY KEY,
  identity TEXT UNIQUE NOT NULL,
  data JSONB NOT NULL,
  revision INTEGER NOT NULL DEFAULT 1,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE tracked_sources ADD COLUMN runtime JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE reading_categories (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 40),
  parent_id TEXT REFERENCES reading_categories(id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX reading_categories_name_idx
  ON reading_categories (COALESCE(parent_id, ''), lower(name));
ALTER TABLE tracked_sources ADD COLUMN category_id TEXT
  REFERENCES reading_categories(id) ON DELETE SET NULL;
ALTER TABLE events ADD COLUMN reading_category_id TEXT
  REFERENCES reading_categories(id) ON DELETE SET NULL;
CREATE INDEX events_reading_category_idx ON events(reading_category_id)
  WHERE reading_category_id IS NOT NULL;

CREATE TABLE source_articles (
  source_id TEXT NOT NULL REFERENCES tracked_sources(id) ON DELETE CASCADE,
  event_uid TEXT NOT NULL REFERENCES events(uid) ON DELETE CASCADE,
  PRIMARY KEY(source_id, event_uid)
);
CREATE INDEX source_articles_event_idx ON source_articles(event_uid);
CREATE TABLE briefing_notes (
  cache_key TEXT PRIMARY KEY,
  event_uid TEXT NOT NULL REFERENCES events(uid) ON DELETE CASCADE,
  input_text TEXT NOT NULL,
  status TEXT NOT NULL,
  data JSONB NOT NULL DEFAULT '{}',
  error TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  started_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX briefing_notes_pending_idx ON briefing_notes(created_at) WHERE status='queued';

CREATE TABLE stt_schema_migrations (name TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX jobs_status_created_idx ON jobs(status, created_at, id);
CREATE INDEX jobs_library_idx ON jobs USING gin(details jsonb_path_ops);
CREATE TABLE stt_workers (
    id TEXT PRIMARY KEY, last_seen TIMESTAMPTZ NOT NULL DEFAULT now(), job_id TEXT
);
CREATE INDEX stt_workers_seen_idx ON stt_workers(last_seen);
INSERT INTO stt_schema_migrations(name,checksum) VALUES ('001_library_indexes.sql','2f056d11f2f7c4164174c1ce8a199df63b7cb1eec19e72107fdd4c2f85ff974c');
INSERT INTO stt_schema_migrations(name,checksum) VALUES ('002_worker_heartbeats.sql','6842f06619a6f9d0daa5c940690633955403a90aa3962f2e7b00928591acec3a');
INSERT INTO stt_schema_migrations(name,checksum) VALUES ('schema.sql','cfa3fbc1b2e52572c4af1592bab5029637c6d3089744ce18573ba34bd1f20a9c');
