# 跨服務瀏覽器測試

[English](README.md) · **繁體中文**

Playwright 以 Chromium 操作兩個服務。整合流程使用真實 FastAPI、背景 Worker 和 PostgreSQL 15，下載、RSS、Whisper 與 LLM 使用固定測試資料。無需 GPU 或正式憑證。實機推論另見 [GPU 驗收](../docs/gpu-smoke.md)。

## 本機執行

準備 Docker Engine、Node.js 20+、Python 3.12 和 uv。在專案根目錄執行下列指令。Docker 僅用於建立一次性測試資料庫。

```sh
make e2e-setup
make e2e
```

`serve.py` 在隨機本機連接埠建立獨立 PostgreSQL，忽略應用的 `.env`。每個案例重啟服務並重設資料，因此只開一個 Playwright worker。結束時清除容器、子程序與暫存音檔。

Linux 上 `make e2e` 與 `make k8s-smoke-stt` 共用同一使用者的執行鎖，預設至少需要 4096 MiB 可用記憶體。資源不足時可在 GitHub Actions 手動執行 Browser E2E。

## 測試範圍

| 案例 | 驗證重點 |
|---|---|
| `flows.spec.ts` | 檔案、URL、RSS、取消與重試、程序中斷恢復、跨服務轉錄與收藏、筆記和匯出 |
| `reading-ui.spec.ts` | 搜尋、篩選、空白狀態、錯誤恢復與行動版導覽 |
| `stt-ui.spec.ts` | 上傳進度、重複提交、過期回應、鍵盤操作與時間軸 |
| `briefing.spec.ts` | 簡報與閱讀流程 |
| `tracking.spec.ts` | 來源管理與追蹤流程 |

兩組 UI 測試透過瀏覽器攔截請求，模擬錯誤與競態。整合流程另以真實 multipart 請求上傳。未處理的瀏覽器 JavaScript 例外會使測試失敗。

## 排查失敗

預設 Scraper、STT、控制程序分別使用 18797、18798、18799。埠號衝突時可設定 `E2E_SCRAPER_PORT`、`E2E_STT_PORT`、`E2E_CONTROL_PORT`。指定 Python 請使用 `E2E_PYTHON`。

```sh
cd e2e
npm run report
# 將路徑換成失敗案例的實際檔案
npx playwright show-trace test-results/CASE/trace.zip
```

分享 `test-results/` 前先檢查截圖、影片、請求與日誌。CI 使用同一份 checkout 驗證兩個服務，觸發條件見[建置規則](../docs/specs/001-monorepo-migration/README.zh-TW.md)。
