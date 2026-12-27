CREATE TABLE IF NOT EXISTS daily_runs (
  date          DATE PRIMARY KEY,
  daily_summary TEXT NOT NULL DEFAULT '',
  generated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS events (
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
CREATE INDEX IF NOT EXISTS events_date_idx ON events(date);
CREATE INDEX IF NOT EXISTS events_source_idx ON events(source);

-- 新欄位 body_lang ('zh'/'en'/null) — 標記 body 語言。
-- 統一資料流(蒐集→STT→翻譯→摘要)用,translate-day 看這欄決定該不該翻。
-- 既有資料 body_lang=null,視為「未翻譯」;已知中文 feed backfill 為 'zh'
-- 以免重複送翻譯。新增 zh feed 需手動 UPDATE 或讓 LLM 跑一次再回 zh。
ALTER TABLE events ADD COLUMN IF NOT EXISTS body_lang TEXT;
ALTER TABLE events ADD COLUMN IF NOT EXISTS processing JSONB NOT NULL DEFAULT '{}';
CREATE TABLE IF NOT EXISTS event_reading (
  event_uid TEXT PRIMARY KEY REFERENCES events(uid) ON DELETE CASCADE,
  state JSONB NOT NULL DEFAULT '{}'
);

UPDATE events SET body_lang = 'zh'
WHERE body_lang IS NULL AND feed_name IN (
  '經濟日報 國際', '經濟日報 焦點',
  '老王愛說笑', '游庭皓的財經皓角', '清流君', '財女珍妮'
);

CREATE TABLE IF NOT EXISTS trending_runs (
  month         TEXT PRIMARY KEY,
  generated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  lookback_days INTEGER NOT NULL,
  count         INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS trending_repos (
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

CREATE TABLE IF NOT EXISTS bookmarks (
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
CREATE INDEX IF NOT EXISTS bookmarks_source_idx ON bookmarks(source);

CREATE TABLE IF NOT EXISTS monthly_digests (
  collection_key TEXT NOT NULL,
  month          TEXT NOT NULL,
  digest_text    TEXT NOT NULL,
  model          TEXT,
  source_count   INTEGER NOT NULL,
  generated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (collection_key, month)
);

CREATE TABLE IF NOT EXISTS github_releases (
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
CREATE INDEX IF NOT EXISTS github_releases_repo_idx ON github_releases(repo);
CREATE INDEX IF NOT EXISTS github_releases_published_at_idx ON github_releases(published_at DESC);
-- stt-ai-worker 的 PG schema。
--
-- 設計成 idempotent (CREATE TABLE IF NOT EXISTS),服務啟動時跑一次。
-- v0.1.0 上線前都靠這支處理 schema 演進;之後再導入 alembic。
--
-- 兩張表:
--   transcripts —— 一次轉檔的成品(文字 + SRT),standalone 使用者直接看這張。
--   jobs        —— 一次轉檔請求的生命週期狀態,完成時 FK 到 transcripts。

CREATE TABLE IF NOT EXISTS transcripts (
    id          BIGSERIAL PRIMARY KEY,
    topic       TEXT NOT NULL,
    language    TEXT,
    duration    REAL,
    text        TEXT NOT NULL,
    srt         TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS jobs (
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

CREATE INDEX IF NOT EXISTS jobs_created_at_idx ON jobs (created_at DESC);

-- 向後相容：舊 jobs 保留，缺少來源的未完成任務會標記 error。
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source JSONB;

ALTER TABLE jobs ADD COLUMN IF NOT EXISTS details JSONB NOT NULL DEFAULT '{}';
