# Finance Brief · Scraper

**English** · [繁體中文](README.zh-TW.md)

Collect financial news, research, audio, video and GitHub releases in one workspace. Store results in PostgreSQL, request transcripts and generate translated summaries and daily briefings.

## Connect

After [deploying on K3s](../../README.md), run `make k8s-forward` from the repository root. Open <http://localhost:8080> or the [API reference](http://localhost:8080/docs).

## Reading and source management

- **Home** (`/`) links to monthly digests, releases, bookmarks and STT. Filter by category in the sidebar. Drag an article or use the move action to reclassify it.
- **Sources** (`/tracking/sources`) supports RSS, YouTube, podcasts, public pages and GitHub repositories. Preview feeds, adjust keywords, pause or refresh one source. Initialization seeds PostgreSQL from `config/repos.yaml`. Later edits use the database.
- **Reading queue** (`/tracking`) collects feedback, highlights, weekly plans and notes. Generate Chinese summaries with references to source paragraphs. Refresh a source manually if the queue is empty.
- PostgreSQL stores each refresh interval. Set `TRACKING_SCHEDULER_ENABLED=1` to enable background scheduling. Manual updates work independently.
- Inspect `/metrics` and `/api/diagnostics` for process and job status. Keep the UI and API on a trusted network.

## Sources and processing

| Source | Examples |
|---|---|
| News | Hacker News with configurable score threshold and custom RSS |
| Research | arXiv categories and limits, Hugging Face Papers |
| Finance | Economic Daily News, CNBC, MarketWatch and Yahoo Finance RSS |
| Media | YouTube channels and podcast RSS with on-demand STT |
| Releases | GitHub repository release notes |

Collection filters by time, score and duplicates, classifies items and writes to PostgreSQL. Request transcription from a media event, or start translation and summarization on demand. Collection can proceed independently of GPU and model availability.

## Configuration

`config/repos.yaml` defines default repositories, feeds, arXiv categories, prompts, length limits and output options. Rebuild the image after changing this bundled file. Edit active reading sources through the UI.

| Deployment, ConfigMap or Secret variable | Purpose |
|---|---|
| `PG_DSN` | Required PostgreSQL connection string |
| `GITHUB_TOKEN` | Required GitHub Releases token |
| `VLLM_BASE_URL` | OpenAI-compatible gateway |
| `VLLM_MODEL` | Model name, discovered from the gateway when empty |
| `VLLM_API_KEY` | Gateway credentials, optional for unauthenticated gateways |
| `STT_BASE_URL` | STT service address |
| `LOOKBACK_DAYS` | Collection window, default 1 day |
| `RETENTION_DAYS` | Retention period |
| `PORT` | HTTP port, default 8080 |

## Code guide

Paths are relative to [finance_scraper](src/finance_scraper/).

| Task | Entry points |
|---|---|
| Source discovery and collection | `services/source_discovery.py`, `services/collection.py` |
| Daily processing | `processing/by_day.py` |
| Events, bookmarks and tracking | `services/feeds_api.py`, `services/library_api.py`, `services/tracking_api.py` |
| Reading and briefing views | `outputs/templates/` |

## Tests

Start at the repository root. Leave `TEST_PG_DSN` unset for unit tests.

```sh
cd services/scraper
uv sync --frozen --group dev
uv run --frozen python -m pytest -q
```

**Integration tests clear tables.** Run `alembic upgrade head` from `database/` against disposable PostgreSQL 15 before setting `TEST_PG_DSN` and repeating pytest for source, preference and category tests. Never use production credentials. See [shared Python modules](../../shared/README.md) for development and image builds.

## API

| Endpoint | Purpose |
|---|---|
| `GET /healthz` and `GET /readyz` | Liveness and database readiness |
| `POST /api/run` | Start the pipeline with optional `?date=` |
| `GET /api/status` | Current run |
| `GET /api/feeds` and `GET /api/feeds/events` | Sources and events |
| `POST /api/translate-day` | Translate a day |
| `POST /api/summarize-day` | Summarize a day |
| `POST /api/transcribe-event` | Submit a media event to STT |
| `GET /api/bookmarks/uids`, `POST /api/bookmarks`, `DELETE /api/bookmarks/{uid}` | List, create and delete bookmarks |
| `POST /api/run-monthly` | Generate a monthly digest |
| `POST /api/run-releases` | Fetch GitHub releases |

See the [full API reference](http://localhost:8080/docs).
