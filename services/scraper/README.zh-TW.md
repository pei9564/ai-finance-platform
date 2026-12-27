# Finance Brief · Scraper

[English](README.md) · **繁體中文**

自動化的金融與技術情報收集、翻譯、摘要系統。從新聞、論文、財經媒體、YouTube／Podcast、GitHub Releases 抓取最新內容，經 STT 轉逐字稿、LLM 翻譯與摘要，最後寫入 PostgreSQL 並產生每日簡報網頁。

## 執行

依[平台部署流程](../../README.zh-TW.md)在 K3s 部署後，從專案根目錄執行 `make k8s-forward`。
開啟 <http://localhost:8080>，API 文件在 <http://localhost:8080/docs>。

## 閱讀台與來源管理

- 首頁 `/` 保留月報、GitHub Releases、收藏與 STT 入口。從側欄選取分類，可以拖曳文章或按「移動分類」調整歸屬。
- 「閱讀來源編輯」`/tracking/sources` 支援 RSS、YouTube、Podcast、公開網頁及 GitHub 專案。可預覽、調整關鍵字、暫停或單獨更新。首次初始化會把 config/repos.yaml 的預設來源寫入 PostgreSQL，之後以資料庫清單為準。
- 「今日待讀」`/tracking` 可回饋興趣、檢視精選、加入本週計畫、記錄筆記，並讓模型整理附來源段落的中文摘要。尚未收集文章時可先到來源頁手動更新。
- 每個來源的更新頻率會存入資料庫。背景排程預設關閉，需在 Scraper 環境設定 `TRACKING_SCHEDULER_ENABLED=1` 才會執行。手動更新不受影響。
- `/metrics` 和 `/api/diagnostics` 提供程序與任務狀態。管理介面和 API 供受信任的內網使用。

## 功能

**五種來源**

| 來源 | 內容 |
|---|---|
| 新聞 | HackerNews（分數門檻可調）+ 任意 RSS |
| 論文 | arXiv（可選分類、抓取上限）+ HuggingFace Papers |
| 財經 | 經濟日報、CNBC、MarketWatch、Yahoo Finance 等 RSS |
| 影音 | YouTube 頻道、Podcast RSS — 手動送至 `stt-ai-worker` 轉逐字稿 |
| Releases | 追蹤 GitHub repo 的 release notes |

**處理流程**

採集時依時間窗、分數與重複項目篩選內容，分類後寫入 PostgreSQL。從閱讀台選取影音事件才會送出轉錄，翻譯與摘要也可按需觸發。採集時不必等待 GPU 或模型回應。

## 設定

主要設定在 `config/repos.yaml`：追蹤的 repo、RSS 來源、arXiv 分類、各來源的摘要 prompt 與長度上限、輸出開關。預設映像內含這份檔案，修改後需重建映像。日常追蹤來源請直接在閱讀台編輯。

環境變數（Deployment、ConfigMap 和 Secret）：

| 變數 | 用途 |
|---|---|
| `PG_DSN` | PostgreSQL 連線字串（必填） |
| `GITHUB_TOKEN` | 讀取 GitHub Releases（必填） |
| `VLLM_BASE_URL` | LLM gateway 位址（OpenAI 相容） |
| `VLLM_MODEL` | 模型名稱，留空自動向 gateway 偵測 |
| `VLLM_API_KEY` | gateway 金鑰（無驗證可留空） |
| `STT_BASE_URL` | `stt-ai-worker` 位址 |
| `LOOKBACK_DAYS` | 回溯天數，預設 1 |
| `RETENTION_DAYS` | 資料保留天數 |
| `PORT` | 服務埠號，預設 8080 |

## 程式導覽

以下路徑以 [finance_scraper](src/finance_scraper/) 為起點。

| 工作 | 入口 |
|---|---|
| 探索與收集來源 | `services/source_discovery.py`、`services/collection.py` |
| 按日處理內容 | `processing/by_day.py` |
| 事件、收藏與追蹤 API | `services/feeds_api.py`、`services/library_api.py`、`services/tracking_api.py` |
| 閱讀台與簡報畫面 | `outputs/templates/` |

## 測試

在專案根目錄執行。單元測試請保持 `TEST_PG_DSN` 未設定。

```sh
cd services/scraper
uv sync --frozen --group dev
uv run --frozen python -m pytest -q
```

資料表由平台 Alembic 管理。要跑含來源、閱讀偏好及分類的測試，先在隔離的 PostgreSQL 15 執行平台 database 目錄的 `alembic upgrade head`，再設定 `TEST_PG_DSN` 執行 `uv run --frozen python -m pytest -q`。測試會清空測試資料表，請勿連線正式資料庫。

本機開發與映像建置請參考[共用 Python 模組](../../shared/README.zh-TW.md)。

## API

主要端點：

| 端點 | 說明 |
|---|---|
| `GET /healthz` `GET /readyz` | 健康檢查（readyz 會檢查 PG） |
| `POST /api/run` | 背景執行 pipeline（可帶 `?date=`） |
| `GET /api/status` | 目前執行狀態 |
| `GET /api/feeds` `GET /api/feeds/events` | 來源與事件列表 |
| `POST /api/translate-day` | 翻譯指定日期 |
| `POST /api/summarize-day` | 摘要指定日期 |
| `POST /api/transcribe-event` | 對影音事件補轉逐字稿 |
| `GET /api/bookmarks/uids`、`POST /api/bookmarks`、`DELETE /api/bookmarks/{uid}` | 收藏管理 |
| `POST /api/run-monthly` | 月度摘要 |
| `POST /api/run-releases` | 抓取 GitHub Releases |

完整清單見 <http://localhost:8080/docs>。
