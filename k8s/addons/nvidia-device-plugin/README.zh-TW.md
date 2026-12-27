# NVIDIA Device Plugin 候選版本 v0.20.1

[English](README.md) · **繁體中文**

[實測基準](../../requirements.yaml) 為 v0.17.0。此目錄供升級驗證，尚未通過實機驗收。既有叢集請先確認管理方式，勿與 [Helm](../../helm/README.zh-TW.md) 或 GPU Operator 重複安裝。

`upstream.yaml` 原封不動保存 [NVIDIA v0.20.1 官方 static manifest](https://github.com/NVIDIA/k8s-device-plugin/blob/v0.20.1/deployments/static/nvidia-device-plugin.yml)，
授權為 Apache-2.0（附 LICENSE）。K3s 差異只在 `k3s.yaml`：
指定 NVIDIA runtime、GPU 節點 selector、初始化失敗時報錯及 CPU／RAM 資源。

本 addon 不包含驅動或 Container Toolkit，也不由 app overlay 自動部署。
從專案根目錄執行 `make k8s-gpu-render` 離線預覽。

## 安裝條件

目標節點要有 `finance.node/role=gpu`、可用的 `nvidia-smi` 及 `nvidia-container-runtime`，
K3s 要已偵測到 runtime，叢集須有 `RuntimeClass/nvidia`。

核對 context 和現有 DaemonSet 差異後，僅在規劃好的維護窗口執行。

```bash
make k8s-target
make k8s-gpu-install
kubectl -n kube-system get pods -l name=nvidia-device-plugin-ds -o wide
kubectl get nodes -l finance.node/role=gpu -o jsonpath='{.items[*].status.allocatable.nvidia\.com/gpu}{"\n"}'
make k8s-doctor
```

## 升級驗證

更新時從指定 release 重新取得 upstream manifest 與 LICENSE，檢查 upstream 差異，
再更新文件版本並執行 render/schema 驗證；不追蹤 latest 或 main。
GPU 主機仍需實測驅動相容性、插件回報與 STT 推論。
