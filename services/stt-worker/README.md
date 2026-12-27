# Voice Notes · STT Worker

**English** · [繁體中文](README.zh-TW.md)

Transcribe uploaded audio, YouTube links and podcast episodes with faster-whisper. Search transcripts, follow timestamps and generate notes linked to the source.

## Connect

After [K3s deployment](../../README.md), run `kubectl -n finance port-forward service/stt-ai-worker 8001:8000`. Open <http://localhost:8001> or the [API reference](http://localhost:8001/docs). Configuration comes from `stt-config`, the Deployment and `app-secrets`. Alembic manages PostgreSQL tables before startup, including `jobs` and `transcripts`.

## Transcription workspace

- **Link** — Paste a YouTube, podcast episode or direct audio URL and choose a language.
- **Upload** — Select or drop one audio or video file. Check the displayed size and limits. Keep the page open until transfer finishes.
- **Podcast RSS** — Enter a feed and episode count. Jobs start with the newest episode, subject to the displayed limit.
- **Jobs** — Search recent jobs, filter by status, view progress, reopen transcripts and retry failures. Deleting a job or cancelling all queued jobs requires confirmation.
- **Transcript** — Read, copy or export TXT, SRT, Markdown or JSON. If clipboard access is blocked on remote HTTP, the page selects the text for manual copying.

After job creation you can leave and reopen it later. `JOBS_WINDOW_HOURS` controls recent history. Advanced settings include batch size. Model and GPU status appear at the bottom. Mobile views stack vertically. Navigate source tabs with arrow keys, Home and End.

### Long recordings and progress

SRT timestamps enable searchable paragraphs and individual copying. Switch to plain text to step through matches. Older transcripts without timestamps open in plain text.

Uploads show bytes and percentage. Cancellation ends when the browser finishes sending data. If you abort, check Jobs in case the server already received it. Queued jobs can be cancelled separately.

Reloading restores the last job, source tab, filters, search and reading mode through same-origin localStorage. These preferences exclude audio and transcripts. Interrupted uploads cannot resume after reload.

The tab title signals completion. Enable desktop notifications in service status on a supported browser over localhost or HTTPS. Keep the page open. Reopening a completed job does not repeat notifications.

### AI notes and Finance Brief

Request a summary, minutes or action items. A background task reuses completed results and allows retries after failure. Notes are stored separately and export to Markdown or JSON with model, time, input length and prompt version. Long transcripts use 4,000-character chunks and hierarchical merging. The limit is 200,000 characters and one active note task. Restarting marks unfinished generation as retryable and preserves completed notes and transcripts.

The worker shares `VLLM_BASE_URL`, `VLLM_MODEL` and `VLLM_API_KEY` with Finance Brief. `LLM_TIMEOUT_SECONDS` defaults to 120. Only generating notes sends transcript content to the model. Check output against the original.

Finance Brief links use the current browser hostname and `SCRAPER_PUBLIC_PORT` (8080). Set `SCRAPER_PUBLIC_URL` to a full browser-accessible URL for another domain or proxy path. `/?job=<job-id>` overrides the last remembered job.

### Citations, edits and history

- References such as `[S1]` become clickable only when matched to source material. Jump to a timestamp or plain text for older jobs. Missing references are marked. Verify the interpretation yourself.
- Save personal edits separately. Switch between your revision, current AI output, first AI output and ten recent versions. Export the selected version as Markdown or JSON.
- Preferences accept 1,000 characters and apply on regeneration. Existing versions survive failed attempts. If another page regenerates notes while you edit, reload before saving.
- Search titles, transcripts and tags across all history in pages of 50, independent of `JOBS_WINDOW_HOURS`. Rename, favorite and add up to 20 tags. Favorites and tags search full history.

Use `GET /library?q=...&tag=...&favorite=true&status=done&page=1`, `PATCH /job/{id}/library` and `PATCH /job/{id}/notes/{mode}`. Regeneration accepts `{"regenerate":true,"instruction":"..."}`. Note exports accept `version=current|ai|original|version:0`. Original transcript and SRT exports stay unchanged.

## Request flow

Submit uploads to `POST /transcribe_file` and poll `GET /job/{job_id}`. One worker runs inference sequentially to limit GPU memory use.

| Task | Entry point |
|---|---|
| Background processing | [worker.py](app/services/worker.py) |
| AI notes | [notes.py](app/services/notes.py) |
| Workspace | [index](app/api/templates/index/) |

## Persistence and recovery

PostgreSQL stores source details in `jobs.source`. Startup requeues queued and running jobs from the beginning. Resubmit legacy jobs missing source details. Retry failed jobs in the UI or through `POST /job/{job_id}/retry`. Queued, running and completed jobs cannot be queued again through retry.

Mount a persistent volume at `UPLOAD_DIR` (default `/data/uploads`). Local development can use `UPLOAD_DIR=./uploads`. Success or deletion removes uploaded audio. Failures and cancellations keep it for retry. URL retries download again.

The in-process `queue.Queue` requires **one replica and one uvicorn process** per job store. Redis is unused. `/healthz` checks worker liveness. `/readyz` also checks PostgreSQL. The K3s startup probe allows time for model loading.

## Resource limits

| Setting | Default or behavior |
|---|---|
| `MAX_UPLOAD_BYTES` and `MAX_DOWNLOAD_BYTES` | 512 MiB each. Oversized uploads return 413. |
| `MAX_AUDIO_SECONDS` | 7200 seconds. Live inference checks format and length with ffprobe. Test models skip it. |
| `MAX_PENDING_JOBS` | 20 running and queued jobs combined |
| `MAX_FEED_EPISODES` | 20 per request. Zero selects the configured cap. Insufficient capacity rejects the whole batch with 429. |
| `MAX_BATCH_SIZE` | 16 |
| `MIN_FREE_DISK_BYTES` | Low space returns 507. Failed transfers remove temporary files. |
| `DOWNLOAD_TIMEOUT_SECONDS` | 600 seconds overall. RSS is limited to 5 MiB and 60 seconds. |

After `MAX_JOB_SECONDS` (7200), the job fails and health checks return 503 so K3s restarts the service. The GPU thread cannot be safely interrupted. New work waits until GPU resources are released. Retry timed-out jobs manually.

Empty or malformed LLM responses fail. Scraper polls for `STT_TIMEOUT_SECONDS` (7200 seconds in deployment). Expiry stops polling while the remote job continues. Check the STT UI.

## Progress and errors

Jobs expose `stage`, `progress`, `error_code` and `retry_hint`. PostgreSQL stores stage and progress in `details` JSONB. Stages cover download, validation, transcription and saving. Transcription estimates progress from processed audio, updating roughly every five seconds or five percentage points. Unknown download durations omit percentages. Completion reaches 100%. Failures retain the last stage and show recovery guidance.

Scraper retains remote job IDs across restarts. Polling resumes without retrying failures. Explicit resubmission retries the existing failed job and creates a replacement only if missing. Translation and summary batches expose per-item progress, stage and retry hints.

## Monitoring and alerts

Both services expose Prometheus `/metrics` for HTTP counts, latency, background outcomes and duration. STT reports queue depth, worker health and upload space. Scraper reports pipeline and STT submissions. Labels use route templates and omit job IDs, source URLs and transcripts.

Responses carry `X-Request-ID`. Scraper forwards valid IDs to STT and the LLM. STT retains the submission ID and logs processing time by `job_id`. Inspect `/diagnostics` on STT or `/api/diagnostics` on Scraper.

Optional `ALERT_WEBHOOK_URL` receives `{service, code, job_id}` for failures, timeouts, HTTP 5xx, database outages and low disk space. Alerts omit content, URLs and credentials. Matching alerts coalesce for five minutes. A bounded queue and five-second timeout limit overhead. Delivery failures are not retried.

Database and disk checks run every 60 seconds. K3s Services include scrape annotations. Configure a collector for history and external alerts for stopped processes.

## Deduplication and retention

Matching source, model settings, language, batch size and topic reuse queued, running or completed IDs on a single replica. URL comparison ignores fragments and utm/fbclid/gclid parameters. Files use SHA-256. Failed jobs allow explicit retry or new submission.

Preview stale failures and unreferenced uploads with `POST /maintenance/prune?days=7`. Back up first and append `&dry_run=false` only to execute. Minimum retention is one day. Pruning preserves running jobs, queued jobs and completed transcripts. Cleanup is manual.

## Provenance and exports

`GET /job/{id}/export?format=json|markdown|srt` returns 409 until complete. JSON and Markdown include source, model settings, language, batch size and timing without server upload paths. Missing historical model settings remain null.

## Tests

From the repository root, create an isolated environment. Leave `TEST_PG_DSN` unset for unit tests with a fake model.

```sh
cd services/stt-worker
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

**Integration tests clear jobs and transcripts.** Use a disposable PostgreSQL database only.

```bash
TEST_PG_DSN=postgresql://test:test@localhost:5432/test .venv/bin/python -m pytest -q
```

These tests exercise source recovery, restart and retry with real PostgreSQL and a simulated model. See [shared Python modules](../../shared/README.md) for local development and builds.
