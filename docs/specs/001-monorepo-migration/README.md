# Monorepo acceptance criteria

**English** · [繁體中文](README.zh-TW.md)

One checkout builds and tests both services together while preserving separate deployments, volumes and image names. See the [architecture decision](../../adr/001-migrate-to-monorepo.md) and [release risks](../../threat-models/ci-cd-supply-chain.md).

## Build rules

[CI routing](../../../scripts/ci/changes.py) selects images and browser tests. Pull requests validate only. A merge to `main` publishes images and updates the [Flux branch](../../../k8s/gitops/README.md) when an image build is required.

| Change | Images | E2E |
|---|---|---|
| Scraper code | Scraper, Database | Run |
| STT code | STT, Database | Run |
| Both services, shared code or image workflow | All three | Run |
| Database code only | Database | Run |
| E2E code or e2e.yml | None | Run |
| Markdown or Kustomize only | None | Skip |
| Manual Platform CI | All three, publishing disabled | Run |

## Acceptance steps

1. Verify both histories with `git merge-base --is-ancestor 26febfe HEAD` and `git merge-base --is-ancestor 7d7c854 HEAD`.
2. Run `python3 -m unittest discover -s tests` for build selection, image checks and tooling.
3. Render all overlays offline with `make k8s-check`.
4. Run pytest in each service using isolated CI environments and disposable databases.
5. Follow the [browser guide](../../../e2e/README.md) to verify transcription, retry, recovery, reading and export.
6. Check the selected builds and skipped publication on the PR. Verify publishing, GPU inference and deployment separately.

When integration fails, compare UI, API and test revisions before debugging. Keep acceptance checks intact.
