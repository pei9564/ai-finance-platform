# 第三方 Helm 套件

[English](README.md) · **繁體中文**

Flux helm-controller 負責安裝 Chart。管理端只需要現有的 Flux CLI、kubectl、Git、Make 和
Python 環境。K3s 內建的 HelmChart 與此處使用的 Flux HelmRelease 分開管理。

| 入口 | 官方 Chart | 目標 namespace | 注意 |
|---|---|---|---|
| make helm-headlamp | headlamp 0.47.0 | finance | 先停用舊 Dashboard，登入用短效 token |
| make helm-monitoring | kube-prometheus-stack 96.11.0 | monitoring | Prometheus、Grafana、exporters 與 CRD，另排資源驗收 |
| make helm-gpu | nvidia-device-plugin 0.17.0 | kube-system | 只供沒有既有外掛的 GPU 叢集使用 |

實測環境已啟用 Headlamp。監控與 GPU Chart 仍為選配。使用 K3s 內建 CLI 時，下列 `kubectl` 請換成 `sudo k3s kubectl`。

## 登入 Dashboard

```sh
kubectl -n finance create token dashboard-viewer --duration=15m
kubectl -n finance port-forward --address=127.0.0.1 service/infra-headlamp 4466:80
```

只在本機 http://127.0.0.1:4466 使用 token，
不要貼到對話、截圖或 Git。選 Nodes 看節點，選 finance 看應用。metrics-server 可用時
才有即時用量。Viewer 不具寫入、讀取 Secret 或 Pod 日誌權限。
舊帳戶綁定不會自動移除，確認無其他使用者後再另行清理。

## 安裝與權限

從 repo 根目錄操作。使用個人 kubeconfig 或在 K3s 主機 執行
`export KUBECTL='sudo k3s kubectl'`。下列 kubectl 範例在 K3s 主機 請使用相同前綴。

```sh
make k8s-target
make flux-check
make helm-install
make helm-check
make helm-status
```

helm-install 從釘選的 Flux 版本匯出清單，只建立缺少的 HelmRelease CRD、
ServiceAccount 和 helm-controller Deployment，不會修改既有控制器或 RBAC。
要求既有 Flux 叢集綁定已包含 helm-controller。缺少時請先審核權限。
Flux 的預設 reconciler 有叢集管理權，應限制 main 寫入和 HelmRelease 建立權。

每個入口需單獨執行一次。它會建立共用的 finance-infra GitRepository 追蹤 main，
再建立獨立的 Kustomization，僅同步該套件子目錄。設計上不會掃描整個 helm 目錄。
首次啟用前先確認 PR 已合併，目標 namespace 沒有同用途套件。
PostgreSQL、Redis、Alert Monitor、應用部署分支與資料庫 Job 保持原管理方式。
日後在 PR 中調整 release.yaml 的版本或 values。合併後已啟用的套件會自動更新。
升級失敗會嘗試 rollback。CRD、資料、PVC 和外部系統需要另外備份與復原。

## Headlamp 切換

已啟用 infra-headlamp 的叢集可直接跳到「登入 Dashboard」。首次安裝時，
若有舊版 finance-headlamp，先縮為零並確認舊 Pod 已退出。保留設定供回復。
沒有舊版時跳過下一段。

```sh
kubectl -n finance scale deployment/finance-headlamp --replicas=0
kubectl -n finance rollout status deployment/finance-headlamp --timeout=90s
```

安裝 Headlamp 並驗證檢視者權限。

```sh
make helm-headlamp
kubectl get nodes --as=system:serviceaccount:finance:dashboard-viewer
kubectl -n finance auth can-i get secrets --as=system:serviceaccount:finance:dashboard-viewer
```

預期可列出節點，Secrets 回答 no。

## 回復舊版

若切換失敗，先確認實際建立的物件。暫停 infra-headlamp Kustomization，再暫停
HelmRelease。待 controller 完成當前操作，縮停新版且確認 Pod 已退出才恢復舊版。

```sh
kubectl -n flux-system patch kustomizations.kustomize.toolkit.fluxcd.io infra-headlamp --type=merge -p '{"spec":{"suspend":true}}'
kubectl -n flux-system patch helmrelease infra-headlamp --type=merge -p '{"spec":{"suspend":true}}'
kubectl -n finance scale deployment/infra-headlamp --replicas=0
kubectl -n finance rollout status deployment/infra-headlamp --timeout=90s
kubectl -n finance scale deployment/finance-headlamp --replicas=1
```

## 監控及 GPU

監控未預設啟用。先核對記憶體及現有 Prometheus Operator，檢視 Chart 預設 RBAC、
node-exporter 主機存取與網路。Prometheus 每分鐘收集兩個服務的 /metrics，
保留 24 小時或 1GB，預設使用暫存空間。Grafana 由 Chart 產生管理密碼，
請用受控方式取得。介面只使用 ClusterIP，可執行
`kubectl -n monitoring port-forward service/infra-monitoring-grafana 3000:80`。
Grafana 自訂內容未配置永久儲存，請在正式使用前另行規劃。

GPU 需要 nvidia RuntimeClass 和 finance.node/role=gpu 標籤。現有 GPU 節點的
DaemonSet 會觸發保護，避免重複註冊同一張 GPU。切換前另排維護時間、停止派工、
匯出舊版及準備回復方案。不要直接刪除現有外掛。
