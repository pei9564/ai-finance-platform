# 共用 Python 模組

兩個服務各自提供 logger 和 request ID 的 ContextVar，透過 finance_common.observability 共用指標、通知與 HTTP middleware。各服務保留自己的 httpx 版本。

- Scraper 使用 uv sync 安裝本機套件。STT 的 pytest 設定會載入共用路徑。E2E 由 serve.py 處理。
- 從 STT 目錄直接執行 Python 或 uvicorn 時，先執行 `export PYTHONPATH="$PWD/../../shared${PYTHONPATH:+:$PYTHONPATH}"`。
- 建置映像時，從 repo 根目錄將 `--build-context finance_shared=./shared` 傳給 Docker Buildx，主要 context 仍為對應的服務目錄。CI 已設定。映像從本機原始碼安裝 finance-common。
- 異動 shared/ 會觸發兩個服務和資料庫映像的建置，以及瀏覽器測試。
