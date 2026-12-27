# NVIDIA Device Plugin candidate v0.20.1

**English** · [繁體中文](README.zh-TW.md)

The [tested baseline](../../requirements.yaml) is v0.17.0. This upgrade candidate still needs hardware verification. Check ownership first to avoid duplicate installations with [Helm](../../helm/README.md) or GPU Operator.

`upstream.yaml` preserves the [official static manifest](https://github.com/NVIDIA/k8s-device-plugin/blob/v0.20.1/deployments/static/nvidia-device-plugin.yml) unchanged under Apache-2.0. See LICENSE. The `k3s.yaml` patch sets the runtime, GPU selector, initialization failure policy and CPU and memory resources.

Install drivers and Container Toolkit separately. Application overlays leave this add-on untouched. Preview offline with `make k8s-gpu-render` from the repository root.

## Prerequisites

The node needs `finance.node/role=gpu`, working `nvidia-smi` and `nvidia-container-runtime`. Confirm K3s detected the runtime and registered `RuntimeClass/nvidia`. Check the context and existing DaemonSet diff before proceeding in a maintenance window.

```bash
make k8s-target
make k8s-gpu-install
kubectl -n kube-system get pods -l name=nvidia-device-plugin-ds -o wide
kubectl get nodes -l finance.node/role=gpu -o jsonpath='{.items[*].status.allocatable.nvidia\.com/gpu}{"\n"}'
make k8s-doctor
```

## Upgrade verification

Fetch the manifest and LICENSE from a specific release. Review upstream changes, update the documented version and validate rendering and schemas. Avoid tracking latest or main. Verify driver compatibility, advertised GPU resources and STT inference on real hardware.
