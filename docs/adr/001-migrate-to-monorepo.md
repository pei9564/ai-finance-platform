# ADR 001　將兩個服務與部署設定移至同一個 Git 儲存庫

## 背景

Scraper 透過 HTTP 提交影音任務並輪詢 STT 的結果。原來的瀏覽器測試必須 checkout 三個 repo，預設取兩個服務各自的 main。單改服務不會觸發跨服務測試，重跑同一個 infra commit 時也可能測到不同的程式。

## 決策

沿用既有 infra 儲存庫，以未壓縮的 Git subtree 匯入兩個服務的 main。保留各自的 Dockerfile、Python 環境和 GHCR 路徑。部署檔與 Makefile 仍在原位。E2E 從同一個 checkout 啟動兩個服務，在一次 PR 內驗證介面、資料儲存與 UI。

| 來源 | 匯入時的 main | 目錄 |
|---|---|---|
| ai-finance-infra | `3cf3a6e` | 根目錄 |
| finance-scraper-service | `26febfe` | `services/scraper/` |
| stt-ai-worker | `7d7c854` | `services/stt-worker/` |

## 取捨

維持三個 repo 也可以透過鎖定 commit、跨 repo 觸發及相容性矩陣達成相同驗證，但每次跨服務變更都需要協調多個 PR。合併儲存庫後，修改者能同時看到兩端的變更，代價是 CI 必須辨識受影響的映像。服務依然能獨立發版及回滾。整併 PR 應使用 merge commit 保留原始歷史。

## 上線與回復

在第一次 main 發布之前，確認兩個 GHCR package 的 Actions 權限，並避免舊工作流程同時發布。K3s 仍使用 overlay 指定的版本。逐一驗證新映像後才更新對應的版本，若需回復，還原該服務的上一個已知可用版本。若要撤回整併，保留原服務 repo 並回復整併的 merge commit。程式碼回復不會自動回復已推送的映像或資料庫。
