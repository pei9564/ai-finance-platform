# AI Finance Platform

[English](README.md) · **繁體中文**

把財經新聞、法說會和 Podcast 整理成可搜尋的閱讀資料庫。用 [Finance Brief](services/scraper/README.zh-TW.md) 追蹤來源、篩選文章，從影音事件進入 [Voice Notes](services/stt-worker/README.zh-TW.md)，搜尋逐字稿、整理筆記並回查原文。

[部署指南](k8s/README.zh-TW.md) · [日常維運](docs/service-operations.md) · [瀏覽器測試](e2e/README.zh-TW.md) · [備份與還原](docs/backup-and-restore.md)

## 雙節點架構

```mermaid
flowchart LR
    subgraph cpu["K3s CPU worker"]
        S["Finance Brief · Scraper"]
    end
    subgraph gpu["K3s control plane + GPU"]
        W["Voice Notes · STT"]
        P[("PostgreSQL 15")]
        V[("Uploads PVC")]
        W --> V
        W --> P
    end
    S -->|HTTP · ClusterIP| W
    S --> P
    S -.-> L["選配 LLM API"]
    W -.-> L
```

Scraper 在 CPU 節點採集內容。STT 以單一程序和記憶體佇列依序執行 faster-whisper，將任務與逐字稿寫入 PostgreSQL。Redis 目前預留。AI 摘要與筆記需要另接模型服務。

預設可單機部署。實測環境透過 [Flux 排程補丁](k8s/gitops/README.zh-TW.md#選配第二節點) 將 Scraper 移到第二台主機。控制平面只有一台，資料庫與上傳檔使用節點本機儲存。CPU 節點離線時，Scraper 需手動切回。

## 連到現有叢集

從專案根目錄操作，先確認目標叢集。若使用 K3s 內建管理指令，先設定 `export KUBECTL='sudo k3s kubectl'`，並將下方獨立的 `kubectl` 換成 `sudo k3s kubectl`。

```sh
make k8s-target
make flux-status
make k8s-verify
```

各介面請分別開一個終端執行。結束時按 Ctrl+C。

| 介面 | 本機網址 | 連線方式 |
|---|---|---|
| Finance Brief | <http://127.0.0.1:8080> | `make k8s-forward` |
| Voice Notes | <http://127.0.0.1:8001> | `kubectl -n finance port-forward service/stt-ai-worker 8001:8000` |
| Headlamp | <http://127.0.0.1:4466> | [取得短效 token 並開啟 Nodes](k8s/helm/README.zh-TW.md#登入-dashboard) |

## 建置與發布

首次建置請依序閱讀 [K3s 安裝](k8s/README.zh-TW.md)、[Flux 啟用與回復](k8s/gitops/README.zh-TW.md) 和 [Helm 套件](k8s/helm/README.zh-TW.md)。工具版本見 [k8s/requirements.yaml](k8s/requirements.yaml)。

| 管理範圍 | 更新方式 |
|---|---|
| Scraper、STT、資料庫結構 | PR 合併至 main 後，CI 建置受影響的映像並發布到 GHCR。Flux 追蹤 deploy/homelab，先跑 Alembic Job，再同步應用。映像 digest 和來源 commit 見部署分支的 release.json。 |
| Headlamp 等第三方套件 | finance-infra 追蹤 main，只同步已啟用的 Helm 套件目錄。監控與 GPU 外掛需各自啟用。 |
| PostgreSQL、Redis、PVC、Services | 依 K3s 手冊初始化。維護前先閱讀[備份與還原](docs/backup-and-restore.md)。 |

## 跨節點驗收紀錄

在部署版本 `7f9134e`，從 Scraper Pod 透過 HTTP 提交 [16 秒英文測試音檔](scripts/validation/fixtures/market.wav) 到 GPU 節點。Whisper medium INT8 的 Worker 處理時間為 **1.339 秒**，命中 8 個預期關鍵字中的 7 個。API 與 PostgreSQL 的逐字稿雜湊一致，測試任務已清除。

這是單次連通性與資料一致性驗收。計時不含完整上傳往返，也未評估模型準確率或外部 LLM。下方 GPU 測試從本機直連 STT，覆蓋的路徑不同。

## 如何驗收

- 等 finance-schema 和 finance-homelab 都 Ready，執行 `make k8s-verify` 唯讀檢查部署版本、端點與 API。
- [GPU smoke test](docs/gpu-smoke.md) 會實際提交短音檔並清理測試資料。先確認記憶體和 GPU 空閒，再執行 `make k8s-smoke-stt`。
- [瀏覽器 E2E](e2e/README.zh-TW.md) 使用隔離的 PostgreSQL 和模擬模型。資源有限時優先用 GitHub Actions 的 Browser E2E。若在本機執行 `make e2e`，需 Docker Engine。兩種重型測試在 Linux 共用帳戶鎖，預設至少需 4096 MiB 可用記憶體。

## 程式碼與文件

| 目錄 | 內容 |
|---|---|
| [services/scraper](services/scraper/README.zh-TW.md) | 資料擷取、每日摘要、閱讀工作台 |
| [services/stt-worker](services/stt-worker/README.zh-TW.md) | Whisper medium INT8 推論、任務佇列、逐字稿與 AI 筆記 |
| [shared](shared/README.zh-TW.md) | 兩個服務共用的監控與通知程式碼 |
| [database](database/README.zh-TW.md) | 共用 Alembic 版本、結構比對與升級測試 |
| [k8s](k8s/README.zh-TW.md) | Kustomize、Flux 和 HelmRelease |
| [scripts](scripts/README.zh-TW.md) | Makefile 呼叫的部署、驗收與備份工具 |
| [tests](tests/) · [e2e](e2e/README.zh-TW.md) | 維運工具測試、叢集演練資料與跨服務瀏覽器測試 |
| [docs](docs/) | [服務維運與資料管理](docs/service-operations.md)、[架構決策](docs/adr/001-migrate-to-monorepo.md)、[CI/CD 威脅模型](docs/threat-models/ci-cd-supply-chain.md) |

[整併驗收與建置規則](docs/specs/001-monorepo-migration/README.zh-TW.md) · [MIT 授權](LICENSE)
