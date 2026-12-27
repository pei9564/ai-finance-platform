# PostgreSQL 15 與 Alembic

[English](README.md) · **繁體中文**

Scraper 與 STT 共用一條 Alembic 歷史。Flux 先執行 finance-schema Job，服務啟動時要求 0002。新增 revision 時須同步更新兩個服務的相容版本檢查，並一起發布。legacy_10.sql 僅供測試舊版升級。

[Flux 部署順序](../k8s/gitops/README.zh-TW.md) · [備份與還原](../docs/backup-and-restore.md)

## 舊庫首次納管前的唯讀預檢

已升級至 `0002` 的資料庫請直接查看 `make flux-status` 和 migration Job。以下工具只檢查尚未記錄 Alembic 版本的舊庫。

在 K3s 主機的專案根目錄執行 `python3 database/check_k3s.py`。透過 sudo k3s kubectl 連到 finance/postgres-0，讀取 catalog。PASS 表示未納管的 public 結構符合 0001。差異需人工核對，不可直接 stamp。

## 隔離測試

使用 Python 3.12 及獨立 PostgreSQL 15。在 database 目錄執行 `python -m pip install -r requirements.txt`，設定 libpq PGHOST、PGDATABASE、PGUSER，密碼使用 PGPASSFILE 或 Secret。執行 `python -m unittest discover -v`。測試帳號需有 CREATEDB，只清除測試建立的隨機資料庫。

確認連到隔離還原副本後，在 database 執行 `alembic upgrade head`，再重跑一次。對照備份逐表核驗筆數、內容、序列與 jobs.transcript_id。此操作不合併業務資料。

- 0001 建立原始 10 張表，已符合基線時只登記版本。
- 0002 增加閱讀與 STT 結構、索引及相容歷史。既有 19 張表需符合結構與三筆 STT checksum，保留原始時間。新庫記錄等效 DDL 的 checksum。
- 比對範圍見 migrations/catalog.sql，固定 PG15 輸出，未涵蓋權限及函式。版本不符、結構漂移或 advisory lock 衝突時停止。禁止直接 stamp 或破壞性降版。
- 新 revision 須在乾淨副本生成排序 catalog JSON，更新 env.py 的 HISTORY 及版本驗證，保留舊基線。不要用正式庫輸出覆蓋預期結構。

## 上線前

取得新備份，隔離還原並驗證升級。確認 Flux 相依順序與 Job 狀態。若交易失敗，檢查 rollback 後版本。已提交的升級需從備份還原至獨立實例，再驗證切換。
