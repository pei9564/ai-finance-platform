# K3s deployment

**English** · [繁體中文](README.zh-TW.md)

Use K3s on Linux with its bundled containerd. Ubuntu is the tested environment. Check the [version matrix](requirements.yaml). The management host needs Git, Make, Python 3.11+, PyYAML, kubectl and Flux CLI. Work from the repository root. Set `export KUBECONFIG=/absolute/path` and select the context, or use `KUBE_CONFIG` and `KUBE_CONTEXT` with Make. On a K3s host, set `export KUBECTL='sudo k3s kubectl'` and replace standalone `kubectl` with `sudo k3s kubectl`.

## Existing clusters

Check `make k8s-target` before running `make flux-status` and `make k8s-verify`. Open Nodes in [Headlamp](helm/README.md#dashboard-sign-in) to inspect placement.

| Role | Workloads | Requirements |
|---|---|---|
| GPU control plane | STT, PostgreSQL, Redis and Scraper on single-node installs | NVIDIA runtime and local PVCs |
| Optional CPU worker | Scraper | Label, taint and [Flux patch](gitops/README.md#optional-second-node). Reapply after rebuilding the cluster. |

## First deployment

### 1. Check the GPU and create the namespace

Install the NVIDIA driver, Container Toolkit and runtime before starting K3s. Configure the device plugin and verify the `nvidia` RuntimeClass and one schedulable GPU. The tested plugin is v0.17.0. Review the [candidate prerequisites](addons/nvidia-device-plugin/README.md) for new nodes. `make k8s-gpu-install` uses unverified v0.20.1. Avoid overwriting the installed version. Doctor reports this difference until hardware validation updates the baseline.

```sh
make k8s-target
make doctor ROLE=gpu PHASE=pre
make k8s-init
```

### 2. Create application and registry credentials

```sh
umask 077
cp -n k8s/secrets.yaml.example k8s/secrets.yaml
# Edit POSTGRES_USER、POSTGRES_PASSWORD、POSTGRES_DB、GITHUB_TOKEN、VLLM_API_KEY
kubectl apply -f k8s/secrets.yaml
```

For the first `ghcr-cred` setup, enter a PAT with package read access at the prompt. Keep generated Secrets out of Git.

```sh
python3 - <<'PY' | kubectl -n finance create -f -
import base64, getpass, json
auth = base64.b64encode(('pei9564:' + getpass.getpass('GHCR PAT ')).encode()).decode()
cfg = json.dumps({'auths': {'ghcr.io': {'auth': auth}}})
print(json.dumps(dict(apiVersion='v1', kind='Secret', metadata={'name':'ghcr-cred'},
                      type='kubernetes.io/dockerconfigjson', stringData={'.dockerconfigjson':cfg})))
PY
```

### 3. Bootstrap data services and enable Flux

```sh
make k8s-bootstrap
kubectl -n finance rollout status statefulset/postgres
make k8s-doctor
make flux-install
make flux-check
make flux-preview
```

Review the source revision, images and target before enabling reconciliation.

```sh
make flux-enable
make doctor ROLE=gpu PHASE=post
```

`k8s-init` creates only missing namespace and upload claim resources. `k8s-bootstrap` also creates missing PostgreSQL, Redis and Services while preserving existing specs. The legacy `k8s-deploy` target is equivalent. Bootstrap stops if Flux owns the deployment, is suspended or cannot be queried. The upload claim may stay Pending until STT is scheduled.

The CPU overlay is for offline rendering and isolated tests. Both overlays share resource names. Never apply an entire overlay to a live cluster. See [GitOps recovery](gitops/README.md).

## Configuration

Submit changes through PRs. Releases generate hashed ConfigMaps. Infrastructure-only changes do not publish application images. Release rendering removes conflicting data/GPU selectors. Use the [second-node instructions](gitops/README.md#optional-second-node) to place Scraper separately. For external vLLM, customize `optional/vllm-external` privately, apply it separately and verify pod connectivity before setting `VLLM_BASE_URL` and `VLLM_MODEL`.

## Storage and migration

`pg-data-postgres-0` and `stt-uploads` use node-local storage. The `/opt/hf-cache` cache can be rebuilt. When migrating from Compose, stop old writers and schedules. Preserve volumes, dumps and uploads. Restore separate copies and check schemas, conflicting keys, foreign keys and sequences. Back up the target, merge only missing rows and verify a second pass adds nothing. Legacy dumps lack the full K3s backup bundle.

See [backup and recovery](../docs/backup-and-restore.md), [optional resources](optional/README.md) and [individually enabled Helm releases](helm/README.md).
