# Monorepo 整併驗收

[English](README.md) · **繁體中文**

使用一份 checkout 完成 Scraper 和 STT 的開發、測試與建置，讓跨服務變更能在合併前一起驗證。保留兩個部署單位、現有資料卷和映像名稱。詳見[架構決策](../../adr/001-migrate-to-monorepo.md)與[發布風險](../../threat-models/ci-cd-supply-chain.md)。

## 現行建置規則

[CI 路徑判斷](../../../scripts/ci/changes.py) 決定映像與 E2E 範圍。PR 只驗證。合併到 main 後，有映像變更才發布並更新 [Flux 部署分支](../../../k8s/gitops/README.zh-TW.md)。

| 變更 | 建置 | 跨服務 E2E |
|---|---|---|
| 只有 scraper 程式碼 | Scraper、Database | 執行 |
| 只有 stt-worker 程式碼 | STT、Database | 執行 |
| 兩個服務、共用程式或映像建置流程 | 三個映像 | 執行 |
| 只有 database 程式碼 | Database | 執行 |
| E2E 程式或 e2e.yml | 無 | 執行 |
| 只有 Markdown 或 Kustomize | 無 | 略過 |
| 手動執行 Platform CI | 三個映像，禁止發布 | 執行 |

## 驗收步驟

1. 執行 `git merge-base --is-ancestor 26febfe HEAD` 及 `git merge-base --is-ancestor 7d7c854 HEAD`。兩個指令都應成功。
2. 執行 `python3 -m unittest discover -s tests` 驗證建置選擇、映像版本檢查和管理腳本。
3. 執行 `make k8s-check` 離線渲染所有 overlay。
4. 在各服務目錄依 CI 使用隔離環境執行 pytest。資料庫測試只使用新建的測試 PostgreSQL。
5. 依 [E2E 說明](../../../e2e/README.zh-TW.md) 執行瀏覽器測試。確認轉錄、重試、中斷恢復、閱讀及匯出。
6. 在 PR 檢查本次差異對應的建置結果，確認發布工作被略過。實際發布、GPU 推論與叢集部署另行驗證。

跨服務測試失敗時，先比對 UI、API 與測試所用的版本。不得移除驗收條件以使整併通過。
