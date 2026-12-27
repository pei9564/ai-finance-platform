CREATE TABLE daily_runs (
  date          DATE PRIMARY KEY,
  daily_summary TEXT NOT NULL DEFAULT '',
  generated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE events (
  uid             TEXT PRIMARY KEY,
  date            DATE NOT NULL REFERENCES daily_runs(date) ON DELETE CASCADE,
  position        INTEGER NOT NULL,
  source          TEXT NOT NULL,
  repo            TEXT,
  event_type      TEXT NOT NULL,
  classification  TEXT,
  title           TEXT NOT NULL,
  url             TEXT NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL,
  impact_level    TEXT,
  ai_summary      TEXT,
  body            TEXT,
  tags            TEXT[] NOT NULL DEFAULT '{}',
  migration_steps TEXT[] NOT NULL DEFAULT '{}',
  feed_name       TEXT,
  score           INTEGER,
  authors         TEXT[] NOT NULL DEFAULT '{}',
  categories      TEXT[] NOT NULL DEFAULT '{}',
  arxiv_id        TEXT
);
CREATE INDEX events_date_idx ON events(date);
CREATE INDEX events_source_idx ON events(source);

ALTER TABLE events ADD COLUMN body_lang TEXT;
ALTER TABLE events ADD COLUMN processing JSONB NOT NULL DEFAULT '{}';
CREATE TABLE event_reading (
  event_uid TEXT PRIMARY KEY REFERENCES events(uid) ON DELETE CASCADE,
  state JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE trending_runs (
  month         TEXT PRIMARY KEY,
  generated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  lookback_days INTEGER NOT NULL,
  count         INTEGER NOT NULL
);

CREATE TABLE trending_repos (
  month       TEXT NOT NULL REFERENCES trending_runs(month) ON DELETE CASCADE,
  rank        INTEGER NOT NULL,
  full_name   TEXT NOT NULL,
  url         TEXT NOT NULL,
  description TEXT,
  language    TEXT,
  stars       INTEGER NOT NULL,
  forks       INTEGER NOT NULL,
  created_at  DATE NOT NULL,
  topics      TEXT[] NOT NULL DEFAULT '{}',
  PRIMARY KEY (month, rank)
);

CREATE TABLE bookmarks (
  event_uid        TEXT PRIMARY KEY,
  source           TEXT NOT NULL,
  title            TEXT NOT NULL,
  url              TEXT NOT NULL,
  ai_summary       TEXT,
  body             TEXT,
  origin           TEXT,
  classification   TEXT,
  impact_level     TEXT,
  event_created_at TIMESTAMPTZ NOT NULL,
  bookmarked_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX bookmarks_source_idx ON bookmarks(source);

CREATE TABLE monthly_digests (
  collection_key TEXT NOT NULL,
  month          TEXT NOT NULL,
  digest_text    TEXT NOT NULL,
  model          TEXT,
  source_count   INTEGER NOT NULL,
  generated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (collection_key, month)
);

CREATE TABLE github_releases (
  uid           TEXT PRIMARY KEY,
  repo          TEXT NOT NULL,
  tag           TEXT NOT NULL,
  name          TEXT NOT NULL,
  url           TEXT NOT NULL,
  body          TEXT,
  ai_summary    TEXT,
  is_prerelease BOOLEAN NOT NULL DEFAULT FALSE,
  published_at  TIMESTAMPTZ NOT NULL,
  collected_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX github_releases_repo_idx ON github_releases(repo);
CREATE INDEX github_releases_published_at_idx ON github_releases(published_at DESC);

CREATE TABLE transcripts (
    id          BIGSERIAL PRIMARY KEY,
    topic       TEXT NOT NULL,
    language    TEXT,
    duration    REAL,
    text        TEXT NOT NULL,
    srt         TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE jobs (
    id              TEXT PRIMARY KEY,
    type            TEXT NOT NULL,
    topic           TEXT,
    language        TEXT,
    batch_size      INT  NOT NULL,
    status          TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ,
    transcript_id   BIGINT REFERENCES transcripts(id) ON DELETE SET NULL,
    error           TEXT
);

CREATE INDEX jobs_created_at_idx ON jobs (created_at DESC);

ALTER TABLE jobs ADD COLUMN source JSONB;

ALTER TABLE jobs ADD COLUMN details JSONB NOT NULL DEFAULT '{}';
