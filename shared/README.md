# Shared Python modules

**English** · [繁體中文](README.zh-TW.md)

Both services use `finance_common.observability` for metrics, notifications and HTTP middleware. Each supplies its own logger, request ID ContextVar and httpx version.

## Local development

[Scraper](../services/scraper/README.md) installs the local package through `uv sync`. [STT](../services/stt-worker/README.md) configures the shared path in pytest. Browser tests use `serve.py`.

When launching Python or uvicorn directly from the STT directory, run `export PYTHONPATH="$PWD/../../shared${PYTHONPATH:+:$PYTHONPATH}"` first.

## Image builds and verification

From the repository root, pass `--build-context finance_shared=./shared` to Buildx. Keep the service directory as the primary context. CI supplies this automatically. Images install `finance-common` from local sources.

```sh
docker buildx build --build-context finance_shared=./shared ./services/scraper
```

Run both service suites after changes, checking request ID propagation and notifications independently. Non-Markdown changes under `shared/` trigger both service builds, the database image and browser tests.
