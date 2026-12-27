# AI Finance Platform

自建 K3s 平台，將法說會、Podcast 和 YouTube 影音轉成可搜尋的逐字稿與附來源的 AI 筆記。資料擷取和推論服務各自建置、部署，共用 PostgreSQL。

## 元件拓樸

```mermaid
flowchart TB
    subgraph host["K3s Cluster (ASUS GPU host)"]
        subgraph k8s["finance namespace"]
            scraper["finance-scraper-service<br/>(Deployment, svc:8080)"]
            stt["stt-ai-worker<br/>(Deployment, GPU, svc:8000)"]
            pg[("PostgreSQL<br/>(StatefulSet, svc:5432)")]
            redis[("Redis<br/>(Deployment, svc:6379)")]
        end
        vllm["vLLM gateway<br/>(External Service / host process)"]
    end

    stt -- "VLLM_BASE_URL" --> vllm
    scraper -- "PG_DSN" --> pg
    stt -- "DB_URL" --> pg
    redis -. "預留，應用尚未使用" .-> scraper
    scraper -- "VLLM_BASE_URL<br/>(external API)" --> vllm
    scraper -- "STT_BASE_URL<br/>(internal DNS)" --> stt
```

Scraper 透過 HTTP 提交轉錄任務，輪詢完成後將逐字稿寫回事件。STT 使用單一 GPU worker，重啟後從 PostgreSQL 恢復未完成的任務。上傳音檔位於節點本機的 `stt-uploads` PVC。

## 連到現有叢集

以下指令從 repo 根目錄執行。ASUS 使用 K3s 內建的 kubectl，已有個人 kubeconfig 時可略過 export。

```sh
export KUBECTL='sudo k3s kubectl'
make k8s-target
make k8s-status
make flux-status
make helm-status
```

在 ASUS 各開一個終端機執行需要的轉發。按 Ctrl+C 即可結束該連線。

| 介面 | 本機網址 | 轉發指令 |
|---|---|---|
| Finance Brief | <http://127.0.0.1:8080> | `make k8s-forward KUBECTL="sudo k3s kubectl"` |
| Voice Notes | <http://127.0.0.1:8001> | `sudo k3s kubectl -n finance port-forward service/stt-ai-worker 8001:8000` |
| Headlamp | <http://127.0.0.1:4466> | `sudo k3s kubectl -n finance port-forward service/infra-headlamp 4466:80` |

用 `sudo k3s kubectl -n finance create token dashboard-viewer --duration=15m` 取得短效 token，只貼到本機 Headlamp 登入頁。選 **Nodes** 看節點，選 **finance** 看服務。

## 建置與發布

首次建置請依序閱讀 [K3s 安裝](k8s/README.md)、[Flux 啟用與回復](k8s/gitops/README.md) 和 [Helm 套件](k8s/helm/README.md)。工具版本見 [k8s/requirements.yaml](k8s/requirements.yaml)。

| 管理範圍 | 更新方式 |
|---|---|
| Scraper、STT、資料庫結構 | PR 合併至 main 後，CI 建置受影響的映像並發布到 GHCR。Flux 追蹤 deploy/homelab，先跑 Alembic Job，再同步應用。映像 digest 和來源 commit 見部署分支的 release.json。 |
| Headlamp 等第三方套件 | finance-infra 追蹤 main，只同步已啟用的 Helm 套件目錄。監控與 GPU 外掛需各自啟用。 |
| PostgreSQL、Redis、PVC、Services | 依 K3s 手冊初始化。維護前先閱讀[備份與還原](docs/backup-and-restore.md)。 |

## 驗收

- 等 finance-schema 和 finance-homelab 都 Ready，執行 `make k8s-verify` 唯讀檢查部署版本、端點與 API。
- [GPU smoke test](docs/gpu-smoke.md) 會實際提交短音檔並清理測試資料。先確認記憶體和 GPU 空閒，再執行 `make k8s-smoke-stt`。
- [瀏覽器 E2E](e2e/README.md) 使用隔離的 PostgreSQL 和模擬模型。ASUS 優先用 GitHub Actions 的 Browser E2E。若在本機執行 `make e2e`，需 Docker Engine。兩種重型測試在 Linux 共用帳戶鎖，預設至少需 4096 MiB 可用記憶體。

## 程式碼與文件

| 目錄 | 內容 |
|---|---|
| [services/scraper](services/scraper/) | 資料擷取、每日摘要、閱讀工作台 |
| [services/stt-worker](services/stt-worker/) | Whisper medium INT8 推論、任務佇列、逐字稿與 AI 筆記 |
| [shared](shared/) | 兩個服務共用的監控與通知程式碼 |
| [database](database/README.md) | 共用 Alembic 版本、結構比對與升級測試 |
| [k8s](k8s/) | Kustomize、Flux 和 HelmRelease |
| [scripts](scripts/README.md) | Makefile 呼叫的部署、驗收與備份工具 |
| [tests](tests/) · [e2e](e2e/) | 維運工具測試、叢集演練資料與跨服務瀏覽器測試 |
| [docs](docs/) | [服務維運與資料管理](docs/service-operations.md)、[架構決策](docs/adr/001-migrate-to-monorepo.md)、[CI/CD 威脅模型](docs/threat-models/ci-cd-supply-chain.md) |
