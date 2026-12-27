# 服務維運與資料管理

以下範例沿用[首頁](../README.md)的本機轉發埠。

## 健康檢查與任務恢復

兩個服務皆提供 `/healthz` 與 `/readyz`。scraper readiness 檢查 PostgreSQL；STT liveness 檢查 worker thread，readiness 另外檢查 PG。STT startup probe 最多等待 30 分鐘讓模型載入。

STT 仍限定單一 replica、單一 uvicorn process；PG 任務恢復不是多 worker 分散式佇列。重啟後 queued / running 任務從頭重新執行，並非從音訊中斷點繼續。舊版沒有來源描述的任務會標為 error，需重新提交。

上傳檔案掛載 `/data/uploads`（K3s `stt-uploads` PVC）。失敗及取消任務保留音檔供手動重試；成功或刪除任務後清理。K3s local-path PVC 依賴原節點磁碟，不能保證節點故障後跨節點恢復。

失敗任務可從 STT UI 按「重試」，或呼叫 `POST /job/{job_id}/retry`。已完成或執行中的任務不能重試。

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
# 預覽，預設保留 7 天；先轉發 STT 服務
curl -X POST 'http://127.0.0.1:8001/maintenance/prune?days=7'
# 核對預覽並完成備份後執行
curl -X POST 'http://127.0.0.1:8001/maintenance/prune?days=7&dry_run=false'
```

完成的逐字稿不會自動刪除；scraper 清理過期資料時保留翻譯、摘要、STT 工作與收藏，重跑蒐集也保留這些成果。清理 STT 目前需手動呼叫。

STT 任務列表可下載 JSON、Markdown、SRT；scraper 事件卡可下載 JSON、Markdown。匯出含來源、處理時間、模型資訊、翻譯前原文與截斷標記；舊資料缺少資訊時不推測補填。

### AI 整理與兩個工作台的入口

STT 的摘要／會議紀錄／待辦事項沿用 `VLLM_BASE_URL`、`VLLM_MODEL`、`VLLM_API_KEY`；Kustomize 的 `stt-config` 也提供相同設定並引用 `app-secrets` 的 API key。修改 LLM 供應者時，請同步調整兩個服務的 ConfigMap。

瀏覽器入口可在 ConfigMap 設定 `STT_PUBLIC_URL`、`SCRAPER_PUBLIC_URL`。留空時連到目前主機名稱搭配服務 port，因此以 Tailscale IP 開頁也會沿用該主機。Kubernetes 使用不同 Ingress 網域／路徑時，請在對應 ConfigMap 設定完整 public URL。public URL 不含 API key，也不要填入叢集內部 DNS。

### 備份與日常閱讀改善

詳見 [K3s 備份與還原](backup-and-restore.md)。

Voice Notes 已支援原文引用定位、修正版／AI 版本保留與全部歷史搜尋；Finance Brief 支援已讀、稍後閱讀、隱藏與閱讀位置恢復。資料庫中的版本、收藏、標籤及閱讀狀態會隨 PostgreSQL dump 一起備份；瀏覽器 localStorage 的畫面位置不包含在伺服器備份。
