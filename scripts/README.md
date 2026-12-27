# Automation tools

**English** · [繁體中文](README.zh-TW.md)

Run `make help` from the repository root. Invoke Python tools as modules, for example `python3 -m scripts.k8s.doctor --help`. Check [version requirements](../k8s/requirements.yaml).

## Choose an operation

- **Offline** — `make k8s-check` renders manifests. [placement.py](k8s/placement.py) previews worker placement for Flux.
- **Read-only** — `make flux-status` and `make k8s-verify` inspect the cluster.
- **Cluster changes** — Confirm `make k8s-target` before [bootstrap](../k8s/README.md) or [Flux reconciliation](../k8s/gitops/README.md).
- **Live GPU jobs** — Confirm idle queues and enough memory before `make k8s-smoke-stt`.

## Modules and callers

| Directory | Modules | Purpose |
|---|---|---|
| [ci](ci/) | changes | Select images and browser tests from changed paths |
| [ci](ci/) | promote_homelab, rollback_homelab | Update `deploy/homelab` during release or manual rollback |
| [k8s](k8s/) | bootstrap, doctor | Initialize resources with `make k8s-bootstrap` and inspect with `make k8s-doctor` |
| [k8s](k8s/) | flux, helm, placement | `make doctor`, Flux setup and previews, Helm controller and packages |
| [ops](ops/) | backup | [Backup and restore](../docs/backup-and-restore.md) |
| [validation](validation/) | check_images, verify_deployment | Offline image checks and read-only deployment verification |
| [validation](validation/) | capacity_guard, smoke_test_stt | Shared E2E and GPU memory guard and lock. The [GPU test](../docs/gpu-smoke.md) submits fixture audio. |
| [common](common/) | kubectl | Shared CLI arguments and command execution |

## Verify changes

```sh
python3 -m unittest discover -s tests
make k8s-check
```

GitHub Actions exercises selected Make targets on a temporary K3s cluster. After moving tools, check the Makefile, workflow paths, imports and tests.

Changing only release tooling or `ci.yml` skips application builds. Shared code or `build-image.yml` changes trigger full builds. Check Platform CI publishing conditions before manually requesting a full build.
