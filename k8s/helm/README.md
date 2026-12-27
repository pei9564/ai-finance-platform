# Third-party Helm packages

**English** · [繁體中文](README.zh-TW.md)

Flux helm-controller installs charts using HelmRelease resources. K3s manages its built-in HelmChart resources separately. The management host needs Flux CLI, kubectl, Git, Make and Python.

| Target | Chart | Namespace | Notes |
|---|---|---|---|
| `make helm-headlamp` | headlamp 0.47.0 | finance | Stop the old dashboard first. Use short-lived tokens. |
| `make helm-monitoring` | kube-prometheus-stack 96.11.0 | monitoring | Plan capacity for Prometheus, Grafana, exporters and CRDs. |
| `make helm-gpu` | nvidia-device-plugin 0.17.0 | kube-system | Only for GPU clusters without a plugin. |

The tested cluster runs Headlamp. Monitoring and GPU charts remain optional. For the K3s CLI, replace standalone `kubectl` with `sudo k3s kubectl`.

## Dashboard sign-in

```sh
kubectl -n finance create token dashboard-viewer --duration=15m
kubectl -n finance port-forward --address=127.0.0.1 service/infra-headlamp 4466:80
```

Use the token only at <http://127.0.0.1:4466>. Keep it out of chat, screenshots and Git. Select **Nodes** for hosts or **finance** for applications. Live usage requires metrics-server. The viewer cannot write resources, read Secrets or inspect pod logs. Remove old bindings separately after confirming no other users depend on them.

## Installation and permissions

From the repository root, use your kubeconfig or set `export KUBECTL='sudo k3s kubectl'` on the K3s host.

```sh
make k8s-target
make flux-check
make helm-install
make helm-check
make helm-status
```

`helm-install` exports the pinned Flux manifests and creates only missing HelmRelease CRD, ServiceAccount and controller Deployment resources. Existing controllers and RBAC remain unchanged. Verify that the Flux cluster binding includes helm-controller. Review missing grants before proceeding. The default reconciler has cluster-admin privileges. Restrict writes to main and HelmRelease creation.

Run each desired target once after merging its PR and ruling out duplicate installations. Each creates or reuses `finance-infra` tracking `main` and creates a dedicated Kustomization for that chart directory. PostgreSQL, Redis, Alert Monitor, application releases and schema Jobs retain their current management.

Change chart versions or values in `release.yaml` through PRs. Enabled charts reconcile after merge. Failed upgrades attempt rollback. Back up and restore CRDs, data, PVCs and external systems separately.

## Headlamp cutover

If `infra-headlamp` is running, go to [sign-in](#dashboard-sign-in). If `finance-headlamp` exists, scale it down, confirm the old pod exits and keep its settings for recovery. Otherwise skip this block.

```sh
kubectl -n finance scale deployment/finance-headlamp --replicas=0
kubectl -n finance rollout status deployment/finance-headlamp --timeout=90s
```

Install Headlamp and verify viewer permissions.

```sh
make helm-headlamp
kubectl get nodes --as=system:serviceaccount:finance:dashboard-viewer
kubectl -n finance auth can-i get secrets --as=system:serviceaccount:finance:dashboard-viewer
```

Node listing should succeed. Secret access should return `no`.

## Restore the old dashboard

Inspect which objects exist. Suspend the Kustomization, then the HelmRelease. Wait for active operations to finish. Scale down the new dashboard and confirm its pod exits before restoring the old deployment.

```sh
kubectl -n flux-system patch kustomizations.kustomize.toolkit.fluxcd.io infra-headlamp --type=merge -p '{"spec":{"suspend":true}}'
kubectl -n flux-system patch helmrelease infra-headlamp --type=merge -p '{"spec":{"suspend":true}}'
kubectl -n finance scale deployment/infra-headlamp --replicas=0
kubectl -n finance rollout status deployment/infra-headlamp --timeout=90s
kubectl -n finance scale deployment/finance-headlamp --replicas=1
```

## Monitoring and GPU

Before enabling monitoring, review memory, existing Prometheus Operators, chart RBAC, node-exporter host access and networking. Prometheus scrapes both services at `/metrics` every minute and retains up to 24 hours or 1 GB on ephemeral storage. Retrieve the chart-generated Grafana password securely. Access the ClusterIP with `kubectl -n monitoring port-forward service/infra-monitoring-grafana 3000:80`. Plan persistent storage for custom dashboards before relying on them.

The GPU chart requires the `nvidia` RuntimeClass and `finance.node/role=gpu` label. An existing DaemonSet blocks duplicate registration. Schedule maintenance, stop new jobs, export the old configuration and prepare recovery before switching. Preserve the existing plugin until the migration is planned.
