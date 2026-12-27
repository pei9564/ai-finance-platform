# AI Finance Platform

**English** · [繁體中文](README.zh-TW.md)

Turn financial news, earnings calls and podcasts into a searchable research library. Follow sources in [Finance Brief](services/scraper/README.md), open a recording in [Voice Notes](services/stt-worker/README.md) and check AI notes against the transcript.

[Deployment](k8s/README.md) · [Operations](docs/service-operations.md) · [Browser tests](e2e/README.md) · [Backup and recovery](docs/backup-and-restore.md)

## Two-node architecture

```mermaid
flowchart LR
    subgraph cpu["K3s CPU worker"]
        S["Finance Brief · Scraper"]
    end
    subgraph gpu["K3s control plane + GPU"]
        W["Voice Notes · STT"]
        P[("PostgreSQL 15")]
        V[("Uploads PVC")]
        W --> V
        W --> P
    end
    S -->|HTTP · ClusterIP| W
    S --> P
    S -.-> L["Optional LLM API"]
    W -.-> L
```

Scraper collects content on the CPU worker. A single STT process runs faster-whisper jobs sequentially from an in-memory queue and stores jobs and transcripts in PostgreSQL. Redis is reserved for future use. Summaries and AI notes require a separate model endpoint.

The default installation runs on one node. The tested cluster uses an optional [Flux placement patch](k8s/gitops/README.md#optional-second-node) to move Scraper to a second host. The cluster has one control plane and uses local storage for uploads and PostgreSQL. If the CPU worker goes offline, moving Scraper back requires manual intervention.

## Connect to an existing cluster

Run these commands from the repository root. Check the target before continuing. For the bundled K3s CLI, set `export KUBECTL='sudo k3s kubectl'` and replace standalone `kubectl` commands with `sudo k3s kubectl`.

```sh
make k8s-target
make flux-status
make k8s-verify
```

Use a separate terminal for each port forward. Press Ctrl+C to stop it.

| Interface | Local URL | Connect |
|---|---|---|
| Finance Brief | <http://127.0.0.1:8080> | `make k8s-forward` |
| Voice Notes | <http://127.0.0.1:8001> | `kubectl -n finance port-forward service/stt-ai-worker 8001:8000` |
| Headlamp | <http://127.0.0.1:4466> | [Sign in and open Nodes](k8s/helm/README.md#dashboard-sign-in) |

## Build and release

Start with [K3s setup](k8s/README.md), then [Flux activation and recovery](k8s/gitops/README.md) and [Helm packages](k8s/helm/README.md). See the [version requirements](k8s/requirements.yaml).

| Component | Update process |
|---|---|
| Scraper, STT and schema | After a merge to `main`, CI publishes affected images to GHCR. Flux follows `deploy/homelab` and runs Alembic before updating applications. See `release.json` on that branch for digests and source commits. |
| Headlamp and other charts | `finance-infra` follows `main` for enabled chart directories. Monitoring and GPU charts are opt-in. |
| PostgreSQL, Redis, PVCs and Services | Bootstrap through the K3s guide. Review [backup and recovery](docs/backup-and-restore.md) before maintenance. |

## Cross-node verification

At release `7f9134e`, the Scraper pod submitted a [16-second English clip](scripts/validation/fixtures/market.wav) to the GPU node over HTTP. Whisper medium INT8 took **1.339 seconds** in the worker. The transcript contained 7 of 8 expected keywords. Transcript hashes matched across the API and PostgreSQL, and the test job was removed.

This single run checked connectivity and data consistency. Worker time excludes the full upload round trip. The run did not measure transcription accuracy or test an external LLM. The repeatable GPU test below connects directly to STT.

## Verification options

- Once `finance-schema` and `finance-homelab` are Ready, run `make k8s-verify` for read-only release, endpoint and API checks.
- The [GPU smoke test](docs/gpu-smoke.md) submits a clip and cleans up its data. Check available memory and GPU activity before running `make k8s-smoke-stt`.
- [Browser E2E](e2e/README.md) uses isolated PostgreSQL and simulated models. Use GitHub Actions on resource-constrained hosts. Local `make e2e` requires Docker Engine. Both heavy tests share a per-user Linux lock and require 4096 MiB of available memory by default.

## Repository guide

| Directory | Contents |
|---|---|
| [services/scraper](services/scraper/) | Collection, daily briefings and reading workspace |
| [services/stt-worker](services/stt-worker/) | GPU inference, job queue, transcripts and notes |
| [shared](shared/) | Observability and notifications |
| [database](database/README.md) | Alembic history, schema checks and upgrade tests |
| [k8s](k8s/) | Kustomize, Flux and Helm releases |
| [scripts](scripts/README.md) | Deployment, validation and backup tools |
| [tests](tests/) · [e2e](e2e/) | Operations tests, cluster fixtures and browser scenarios |
| [docs](docs/) | [Operations](docs/service-operations.md), [architecture decision](docs/adr/001-migrate-to-monorepo.md), [CI/CD threat model](docs/threat-models/ci-cd-supply-chain.md) |

[Monorepo acceptance and build rules](docs/specs/001-monorepo-migration/README.md) · [MIT license](LICENSE)
