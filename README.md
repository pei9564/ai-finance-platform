# AI Finance Platform

自建 K3s 平台，將法說會、Podcast 和 YouTube 影音轉成可搜尋的逐字稿與附來源的 AI 筆記。資料擷取和推論服務各自建置、部署，共用 PostgreSQL。

| 元件 | 職責 |
|---|---|
| [Scraper](services/scraper/) | 收集外部資料，提交轉錄任務、輪詢結果並產生每日摘要 |
| [STT Worker](services/stt-worker/) | 在 4 GB VRAM 的 GPU 上以 faster-whisper INT8 執行 Whisper medium，管理任務佇列、重試和中斷恢復 |
| [部署設定](k8s/) | 以 Kustomize 管理 CPU 與 GPU 環境，分別固定兩個服務的映像版本 |
| [Playwright E2E](e2e/) | 搭配隔離的 PostgreSQL 驗證跨服務流程，以固定資料取代模型和外部下載 |

同一個 PR 可以同步修改 HTTP 介面、兩端實作與測試。詳見[架構決策](docs/adr/001-migrate-to-monorepo.md)、[整併驗收條件](docs/specs/001-monorepo-migration/README.md)和 [CI/CD 威脅模型](docs/threat-models/ci-cd-supply-chain.md)。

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

    scraper -- "PG_DSN" --> pg
    stt -- "DB_URL" --> pg
    redis -. "預留，應用尚未使用" .-> scraper
    scraper -- "VLLM_BASE_URL<br/>(external API)" --> vllm
    scraper -- "STT_BASE_URL<br/>(internal DNS)" --> stt
```

關鍵設計選擇:
- **scraper 透過 STT HTTP API 整合** — 提交任務後輪詢結果，STT 自己管理任務與逐字稿；scraper 將結果寫回事件正文
- **STT 任務持久化** — PG 保存來源描述；單一 worker 使用程序內佇列，重啟時從 PG 恢復未完成任務；上傳音檔保存於 volume / PVC

---

## K3s 部署入口

ASUS 單節點使用 [Flux 自動部署](k8s/gitops/README.md)。執行 `make k8s-target` 確認叢集，
再用 `make k8s-status` 查看 Pod、Service 和 PVC。已由 Flux 接管的應用透過 Git 更新。
用兩個終端機分別轉發服務，確認連線來自 finance namespace。

```bash
make k8s-forward
kubectl -n finance port-forward service/stt-ai-worker 8001:8000
```

Scraper 使用 <http://127.0.0.1:8080>，STT 使用 <http://127.0.0.1:8001>。
無 GPU 的測試叢集可用 `make k8s-render K8S_OVERLAY=cpu` 預覽。

## 首次建置與日常發布

依 [K3s 安裝步驟](k8s/README.md) 建立 Secrets、PVC、資料庫與 Services，
再依 [Flux 操作手冊](k8s/gitops/README.md) 啟用 GitOps。正式主機使用 K3s 內建 containerd。

main → CI → GHCR → deploy/homelab → Flux → K3s。
Flux 先執行 Alembic Job，再管理 Scraper、STT 完整 Deployment 及對應 ConfigMap。
其他基礎資源與[選配監控](k8s/optional/README.md)獨立管理。
日常發布請走 PR。部署分支 release.json 記錄生效的映像 digest 與來源 commit。

```sh
make flux-status
make flux-reconcile
make k8s-verify
make k8s-smoke-stt
```

等待兩個 Kustomization Ready 後再驗收。最後一步會實際提交短音檔並清理測試資料。
維護期間先執行 `make flux-suspend`，結束後執行 `make flux-resume` 並重新驗證。

## 架構筆記

ADR（編排器選型、本地推論 runtime、環境隔離）、逐日工程決策日誌與互動 demo 放在
[`notes`](https://github.com/pei9564/ai-finance-platform/tree/notes) 分支，沒有在持續經營，
所以不放在 `main`。想看架構取捨的來龍去脈再切過去。

`main` 的 `docs/` 只保留操作文件：K3s/Tailscale 安裝、舊資料 遷移、備份與還原。

## 健康檢查與任務恢復

兩個服務皆提供 `/healthz` 與 `/readyz`。scraper readiness 檢查 PostgreSQL；STT liveness 檢查 worker thread，readiness 另外檢查 PG。STT startup probe 最多等待 30 分鐘讓模型載入。

STT 仍限定單一 replica、單一 uvicorn process；PG 任務恢復不是多 worker 分散式佇列。重啟後 queued / running 任務從頭重新執行，並非從音訊中斷點繼續。舊版沒有來源描述的任務會標為 error，需重新提交。

上傳檔案掛載 `/data/uploads`（K3s `stt-uploads` PVC）。失敗及取消任務保留音檔供手動重試；成功或刪除任務後清理。K3s local-path PVC 依賴原節點磁碟，不能保證節點故障後跨節點恢復。

失敗任務可從 STT UI 按「重試」，或呼叫 `POST /job/{job_id}/retry`。已完成或執行中的任務不能重試。

## 瀏覽器端到端測試

Playwright 測試會用 Docker Engine 啟動隔離的 PostgreSQL，並模擬模型與下載。正式服務只在 K3s 執行。
在 ASUS 優先使用 GitHub Actions 的 Browser E2E。Linux 上的 make e2e 和 make k8s-smoke-stt 共用同一帳戶的鎖，預設需 4096 MiB 可用 RAM，可用 FINANCE_TEST_MIN_MIB 調整。這是啟動前檢查，無法限制其他程式後續用量。GPU 驗收另會拒絕其他 CUDA 工作。

[Playwright E2E](e2e/README.md) 會啟動隔離 PostgreSQL、scraper 與 STT，驗證上傳、任務重試、取消、重啟恢復，以及影音轉錄到摘要與收藏的完整 UI 流程。測試無需 GPU 或外部服務 credential，失敗時保留 trace、截圖與影片；GitHub Actions workflow 為 `.github/workflows/e2e.yml`。

`make k8s-doctor` 會檢查選定 context、Ready／可排程節點、homelab 的 data／gpu labels、
GPU allocatable 數量、NVIDIA RuntimeClass、local-path、應用 Secret 的鍵名及 GHCR pull Secret 類型。
缺少必要設定時回傳非零；未建立的 PVC 與等待第一個 Pod 的 Pending PVC 會提示。
此檢查需要 Python 3，不讀取／輸出 Secret 值，也不驗證 credential 是否有效或跨節點網路。

應用 image pins 由 `make k8s-check` 與 CI 檢查，拒絕 latest／main 等未固定版本。

CPU 與 homelab overlays 以 digest 鎖定 Monorepo 的 GHCR 映像。更新時先確認兩個映像可拉取，再更新對應的 `digest` 並執行 `make k8s-check`。
目前目標為 scraper `33734b89873d61e9430f5e801a906ed617607cd1`、
STT `9153e8917e9ff09014a101f967d4c1d5e1f9416e`。
這是部署目標，不代表已發布；GHCR image 可用性仍需發布 CI／實際 pull 確認。
SHA tag 依 CI 的版本慣例追蹤 commit；要完全綁定 image 內容，可改用 Kustomize images 的 `digest: sha256:...`。

## 備份與還原操作

```bash
make flux-suspend
make k8s-backup
make flux-resume
# 僅在需要還原的目的叢集執行下一行，既有 Flux 要先暫停
make k8s-restore BACKUP_SOURCE=/path/to/completed-bundle
```

備份包含 DB 與 uploads，會暫停 app 後恢復原副本數；還原前先驗證完整性，
預設拒絕覆寫非空目的端。只有明確要取代資料才加 `RESTORE_REPLACE=1`。
還原失敗不會重啟 app。首次還原請先將目的 app 設為 0，避免預先初始化／恢復工作。
完整流程、異地保存與失敗處理見 [備份與還原文件](docs/backup-and-restore.md)。

## 任務資源限制

STT 預設上傳／下載 512 MiB、音訊最長 7200 秒、queued＋running 共 20 筆、RSS 單次 20 集、batch_size 最大 16。
0 集數表示抓到設定的上限，不再代表無限；RSS 容量不足時整批拒絕，回 429。
超大上傳回 413，低磁碟空間回 507；失敗上傳會清理暫存檔。
`MAX_UPLOAD_BYTES`、`MAX_DOWNLOAD_BYTES`、`MAX_AUDIO_SECONDS`、`MAX_PENDING_JOBS`、
`MAX_FEED_EPISODES`、`MAX_BATCH_SIZE`、`MIN_FREE_DISK_BYTES` 可調整。
下載總時間由 `DOWNLOAD_TIMEOUT_SECONDS`（600）限制，RSS 有 5 MiB／60 秒上限。
正式 STT 在 GPU 推論前用 ffprobe 驗證音訊格式／長度（測試注入的 fake model 路徑不執行 ffprobe）。

`MAX_JOB_SECONDS`（7200）逾時後將工作標為失敗、健康檢查回 503，由 K3s liveness 重啟服務。
GPU thread 不能安全硬中止；尚未回收 GPU 前不會啟動下一個任務，逾時工作不自動恢復，需手動重試。
LLM HTTP timeout 用 `LLM_TIMEOUT_SECONDS`（120），空白／格式錯誤回覆視為失敗。
scraper STT 輪詢由 `STT_TIMEOUT_SECONDS` 控制；infra 預設 7200 秒，
超時只停止等候，不會取消遠端工作，可到 STT UI 查看它。

## 監控與通知

兩個服務提供 Prometheus 相容的 `/metrics`，包含 HTTP 次數／耗時、背景操作成功／失敗與耗時。
STT 另含 queued jobs、worker_up、uploads 可用磁碟；scraper 含 pipeline／STT 提交數。
labels 使用路由模板，不含 job ID／來源網址／逐字稿，避免無限 cardinality。
每個 HTTP 回應有 `X-Request-ID`，可傳入合法 ID；scraper 會轉送它到 STT／LLM，
STT 保存原提交 request ID，worker logs 用 job_id 連結處理時間。
STT `/diagnostics`、scraper `/api/diagnostics` 提供狀態與磁碟資訊。

可選 `ALERT_WEBHOOK_URL` 接受 JSON `{service, code, job_id}`，預設空白不發通知。
工作失敗／逾時、HTTP 5xx、DB 不可用與低磁碟空間會告警，同類通知 5 分鐘合併，
有限背景佇列與 5 秒 HTTP timeout 避免影響工作；投遞失敗不自動重試。
不傳送全文、URL、credentials 或 webhook 位址。服務每 60 秒檢查 DB／磁碟。
K3s Service 已加 scrape annotations；要保存歷史圖表仍需自行接 Prometheus 等收集器。
進程完全停止時無法自行通知，需外部監控／K3s 告警補足。

## 單人使用的資料管理與匯出

同來源、處理選項與模型設定的 STT 提交會重用尚未失敗的原工作；重複檔案以 SHA-256 判斷並清掉多餘上傳檔。請維持單一 STT replica。

清理失敗紀錄與無引用的上傳暫存檔：

```bash
# 預覽，預設保留 7 天；先使用你的 STT 位址或 make k8s-forward
curl -X POST 'http://localhost:8000/maintenance/prune?days=7'
# 核對預覽並完成備份後執行
curl -X POST 'http://localhost:8000/maintenance/prune?days=7&dry_run=false'
```

完成的逐字稿不會自動刪除；scraper 清理過期資料時保留翻譯、摘要、STT 工作與收藏，重跑蒐集也保留這些成果。清理 STT 目前需手動呼叫。

STT 任務列表可下載 JSON、Markdown、SRT；scraper 事件卡可下載 JSON、Markdown。匯出含來源、處理時間、模型資訊、翻譯前原文與截斷標記；舊資料缺少資訊時不推測補填。

### AI 整理與兩個工作台的入口

STT 的摘要／會議紀錄／待辦事項沿用 `VLLM_BASE_URL`、`VLLM_MODEL`、`VLLM_API_KEY`；Kustomize 的 `stt-config` 也提供相同設定並引用 `app-secrets` 的 API key。修改 LLM 供應者時，請同步調整兩個服務的 ConfigMap。

瀏覽器入口可在 ConfigMap 設定 `STT_PUBLIC_URL`、`SCRAPER_PUBLIC_URL`。留空時連到目前主機名稱搭配服務 port，因此以 Tailscale IP 開頁也會沿用該主機。Kubernetes 使用不同 Ingress 網域／路徑時，請在對應 ConfigMap 設定完整 public URL。public URL 不含 API key，也不要填入叢集內部 DNS。

### 備份與日常閱讀改善

詳見 [K3s 備份與還原](docs/backup-and-restore.md)。

Voice Notes 已支援原文引用定位、修正版／AI 版本保留與全部歷史搜尋；Finance Brief 支援已讀、稍後閱讀、隱藏與閱讀位置恢復。資料庫中的版本、收藏、標籤及閱讀狀態會隨 PostgreSQL dump 一起備份；瀏覽器 localStorage 的畫面位置不包含在伺服器備份。

第三方基礎設施的安裝及 Dashboard 入口見 [Helm 操作手冊](k8s/helm/README.md)。
