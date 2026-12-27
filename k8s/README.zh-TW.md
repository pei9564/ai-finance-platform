# K3s 部署

[English](README.md) · **繁體中文**

使用 Linux K3s Server 內建 containerd。Ubuntu 是實測環境，版本見
[基礎設施依賴表](requirements.yaml)。管理端需 Git、Make、Python 3.11+、
PyYAML、kubectl 與 Flux CLI。從 repo 根目錄操作。使用獨立 kubeconfig 時先設定
`export KUBECONFIG=/absolute/path` 並選定 context。Make 另接受 KUBE_CONFIG、KUBE_CONTEXT。
若在 K3s 主機 使用 `export KUBECTL='sudo k3s kubectl'`，下方獨立 kubectl 也要換成 sudo k3s kubectl。

## 已有叢集

先執行 `make k8s-target` 確認 context，再用 `make flux-status` 和 `make k8s-verify` 查看部署。從 [Headlamp](helm/README.zh-TW.md#登入-dashboard) 的 Nodes 查看節點。

| 角色 | 工作負載 | 限制 |
|---|---|---|
| GPU 控制平面 | STT、PostgreSQL、Redis | NVIDIA runtime 與本機 PVC，單機部署時也執行 Scraper |
| 選配 CPU worker | Scraper | 需標籤、污點與 [Flux 補丁](gitops/README.zh-TW.md#選配第二節點)，重建叢集後需重設 |

## 首次部署

### 1. 確認 GPU 與建立命名空間

GPU 機需 NVIDIA Driver、Container Toolkit、nvidia runtime 和 Device Plugin。
先安裝 runtime 再啟動 K3s，確認能看到 RuntimeClass nvidia 和一張可排程 GPU。
實測環境使用 v0.17.0。新節點可標記 finance.node/role=gpu 後檢視 [Device Plugin 安裝條件](addons/nvidia-device-plugin/README.zh-TW.md)。
make k8s-gpu-install 是尚未實機驗收的 v0.20.1，請勿直接覆蓋現有版本。
doctor 會對候選版本回報差異，驗收後才更新基準。

```sh
make k8s-target
make doctor ROLE=gpu PHASE=pre
make k8s-init
```

### 2. 建立應用與映像拉取憑證

```sh
umask 077
cp -n k8s/secrets.yaml.example k8s/secrets.yaml
# 編輯 POSTGRES_USER、POSTGRES_PASSWORD、POSTGRES_DB、GITHUB_TOKEN、VLLM_API_KEY
kubectl apply -f k8s/secrets.yaml
```

首次建立 ghcr-cred 時，以 getpass 輸入具 packages 讀取權限的 PAT。
請勿將產生的 Secret 寫入 Git。

```sh
python3 - <<'PY' | kubectl -n finance create -f -
import base64, getpass, json
auth = base64.b64encode(('pei9564:' + getpass.getpass('GHCR PAT ')).encode()).decode()
cfg = json.dumps({'auths': {'ghcr.io': {'auth': auth}}})
print(json.dumps(dict(apiVersion='v1', kind='Secret', metadata={'name':'ghcr-cred'},
                      type='kubernetes.io/dockerconfigjson', stringData={'.dockerconfigjson':cfg})))
PY
```

### 3. 初始化資料服務並啟用 Flux

```sh
make k8s-bootstrap
kubectl -n finance rollout status statefulset/postgres
make k8s-doctor
make flux-install
make flux-check
make flux-preview
```

核對預覽的來源版本、映像與目標後再啟用同步。

```sh
make flux-enable
make doctor ROLE=gpu PHASE=post
```

k8s-init 只補 Namespace 和 stt-uploads。k8s-bootstrap 補缺少的 PostgreSQL、Redis、
Services 和這兩項資源，保留既有規格。舊入口 k8s-deploy 同義。Flux 已接管、
暫停或查詢失敗即停止。stt-uploads 可等 STT 排程後才 Bound。
CPU overlay 只供離線渲染與隔離測試。兩種 overlay 共用名稱，勿整份套到正式叢集。
操作與失敗復原見 [GitOps](gitops/README.zh-TW.md)。

## 環境調整

設定改動請走 PR。發布時產生帶 hash 的 ConfigMap。只有 infra 變更時不會自動發布。
預設發布移除互斥的 data/gpu selector。可[將 Scraper 排程到第二節點](gitops/README.zh-TW.md#選配第二節點)。外部 vLLM 請先調整 optional/vllm-external 的位址，
獨立套用該服務並驗證 Pod 連線，再設定 VLLM_BASE_URL 和 VLLM_MODEL。

## 儲存與移轉

pg-data-postgres-0 與 stt-uploads 使用 local-path，綁定原節點。
/opt/hf-cache 可重建。從舊 Compose 移轉時先停止舊寫入者和排程，保留原 Volume、
資料庫 dump 與 uploads。分別還原至隔離副本，核對 schema、同鍵異值、外鍵與序列。
已有資料時僅合併缺漏列，先驗證重跑零新增並備份正式庫。舊 dump 無法當成完整 K3s bundle。
詳見[備份與復原](../docs/backup-and-restore.md)及[選配工具](optional/README.zh-TW.md)。

第三方套件採用 [Flux HelmRelease](helm/README.zh-TW.md)，依需求個別啟用。
