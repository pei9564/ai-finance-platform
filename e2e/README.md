# Cross-service browser tests

**English** · [繁體中文](README.zh-TW.md)

Playwright drives both applications in Chromium. Integration flows exercise FastAPI, background workers and PostgreSQL 15. Downloads, RSS, Whisper and LLM responses use fixtures. No GPU or production credentials are required. See [GPU verification](../docs/gpu-smoke.md) for live inference.

## Run locally

Install Docker Engine, Node.js 20+, Python 3.12 and uv. Run from the repository root. Docker creates a disposable test database.

```sh
make e2e-setup
make e2e
```

`serve.py` starts PostgreSQL on a random loopback port and ignores application `.env` credentials. Each test restarts both apps and resets data, so Playwright uses one worker. Cleanup removes the container, child processes and temporary audio.

On Linux, `make e2e` and `make k8s-smoke-stt` share a per-user lock and require 4096 MiB of available memory by default. On smaller hosts, run Browser E2E in GitHub Actions.

## Coverage

| Suite | Scenarios |
|---|---|
| `flows.spec.ts` | File, URL and RSS submission, cancellation, retry, crash recovery, cross-service transcription, bookmarks, notes and exports |
| `reading-ui.spec.ts` | Search, filters, empty states, recovery and mobile navigation |
| `stt-ui.spec.ts` | Upload progress, duplicate submissions, stale responses, keyboard controls and timeline |
| `briefing.spec.ts` | Briefings and reading |
| `tracking.spec.ts` | Source management and tracking |

The UI suites intercept requests to simulate errors and races. Integration flows send real multipart uploads. Unhandled browser exceptions fail tests.

## Troubleshooting

Scraper, STT and the controller default to ports 18797, 18798 and 18799. Override with `E2E_SCRAPER_PORT`, `E2E_STT_PORT` and `E2E_CONTROL_PORT`. Select Python with `E2E_PYTHON`.

```sh
cd e2e
npm run report
# Replace CASE with the failed test directory
npx playwright show-trace test-results/CASE/trace.zip
```

Review screenshots, videos, requests and logs before sharing `test-results/`. CI tests both services from one checkout. See [build rules](../docs/specs/001-monorepo-migration/README.md).
