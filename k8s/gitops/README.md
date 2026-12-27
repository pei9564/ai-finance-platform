# Homelab GitOps

**English** · [繁體中文](README.zh-TW.md)

`main → CI → GHCR → deploy/homelab → Flux → K3s`

CI records image digests and source commits in `release.json`. A single-service release preserves the other service version. `finance-schema` runs the Alembic Job in `migration/`. The dependent `finance-homelab` manages both complete Deployments and hashed ConfigMaps. Reconciliation can overwrite manual changes to environment variables, images and mounts. PostgreSQL, Redis, Services, PVCs, Secrets, monitoring and Flux have separate owners.

| Flux source | Branch | Scope |
|---|---|---|
| `finance-homelab` | `deploy/homelab` | Apply applications after `finance-schema` succeeds |
| `finance-infra` | `main` | Enabled [Helm packages](../helm/README.md), independent of app releases |

## First installation

Complete [bootstrap](../README.md) and run `make doctor PHASE=pre` on the management host. `ROLE=server` is the default. `ROLE=gpu` adds driver and Toolkit checks. `ROLE=cpu-agent` checks API and client versions only. Joining an agent requires no Flux reinstall. Use `PHASE=post` to check CRDs, controllers, permissions, revisions, storage and Secret keys. For access errors, check `make k8s-target`, `kubectl auth can-i` and the namespace. Keep credentials and raw logs private.

**Activation writes to the database.** Back up and rehearse on an isolated restore first. Stop before `make flux-enable` to review the remote deployment templates, selectors, containers, STT Recreate strategy, image changes and server dry run. Investigate drift against Git before proceeding.

```sh
make flux-install
make flux-check
make flux-preview
make flux-enable
```

Installation creates only source-controller and kustomize-controller. Existing installations are checked. Match the CLI to `requirements.yaml`. Before upgrades, export current settings, review compatibility, schedule maintenance and test on a separate cluster. Update the version matrix and generate manifests with `flux install --export --components=source-controller,kustomize-controller --version=<version>`. Review `kubectl diff`, CRDs and RBAC before server-side apply. On failure, preserve resources and CRDs, inspect rollout and events, and confirm compatibility before restoring prior controller manifests.

Activation creates missing source, schema and application objects from `homelab.yaml` in order. It preserves existing settings and suspension. Once both Kustomizations are Ready, check revisions, Job, images and APIs.

## Maintenance and verification

```sh
make flux-status
make k8s-verify
```

These checks are read-only. To request reconciliation, run `make flux-reconcile` and wait for the new revision to become Ready.

The [GPU test](../../docs/gpu-smoke.md) `make k8s-smoke-stt` submits real audio through Chromium and cleans up afterward. Install Node, then run `npm ci` and `npx playwright install chromium` in `e2e/`. Confirm the GPU and job queues are idle.

`make flux-suspend` pauses applications then schema. Services, data, source synchronization and Git publishing remain active. Review the latest release before `make flux-resume` and verify again. If migration fails, keep the dependency, inspect schema conditions and the Job, then publish a corrected Job in a new commit. Preserve PVCs. Rolling back images leaves Alembic unchanged.

## Application rollback

1. Confirm jobs are idle. Run `make flux-suspend`. CI can still publish.
2. Run `git fetch origin deploy/homelab` and `git log --format='%H %s' origin/deploy/homelab`. In Actions, choose **Rollback homelab** on `main`. Set `expected` to the current deployment SHA and `target` to a historical deployment SHA, both 40 characters. Leave `apply` off. Check both digests, GHCR availability and configuration compatibility.
3. Repeat with identical inputs and `apply` enabled. The new commit changes only application images and provenance. ConfigMaps, Job and schema stay intact. Targets must postdate runtime DDL removal and have identical migration directories. If a release races the rollback, preview again. Never force-push.
4. Confirm the remote HEAD still matches the new commit. Run `make flux-resume`, `make flux-reconcile` and `make flux-status`. Once both revisions match, run `make k8s-verify`. Check capacity before GPU testing. To undo, preview a rollback targeting the original `expected`. Later releases from `main` update only the selected services.

## Optional second node

Default releases support single-node placement. Label the CPU worker `finance.node/role=worker` and taint it `finance.node/dedicated=worker:NoSchedule`. Verify image pulls, DNS, PostgreSQL, STT and external API access from that node. Keep the GPU and local PVCs on the original host.

[scraper-worker.yaml](scraper-worker.yaml) replaces the entire `patches` list on the `finance-homelab` Kustomization. **Stop if other patches exist.** Confirm idle jobs and valid backups. Schedule downtime because `maxSurge=0` and `maxUnavailable=1` permit an interruption. Terminating pods may still overlap. For strict separation, scale Scraper to zero through Flux and wait for old pods to exit first. The patch survives releases and image rollbacks. Reapply it after cluster recreation.

```sh
kubectl -n flux-system get kustomization finance-homelab -o jsonpath='{.spec.patches}'
```

Apply only if the list is empty. Rescheduling can occur without changing the deployment SHA.

```sh
kubectl -n flux-system patch kustomization finance-homelab --type=merge --patch-file k8s/gitops/scraper-worker.yaml
```

Wait for `status.observedGeneration` to match `metadata.generation` and for `finance-homelab` to be Ready. Verify placement.

```sh
make flux-preview
make k8s-verify
kubectl -n finance get pods -l app=scraper -o wide
```

Worker loss requires manual fallback. Confirm the old process stopped and this is the only patch before restoring default placement. Keep the worker taint. Wait for Flux and verify again.

```sh
kubectl -n flux-system patch kustomization finance-homelab --type=merge -p '{"spec":{"patches":null}}'
```
