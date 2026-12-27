# ASUS Docker Engine 移除前稽核

2026-12-27 結論為保留 Engine。正式 finance 服務已交由 K3s，
另一專案仍在執行，另有 13 個停止的容器與未移轉的 volume。
本機 Playwright E2E 也會啟動隔離 PostgreSQL。建議使用 GitHub 託管 runner 執行 E2E。
不得在桌面同時啟動另一套 K3s、瀏覽器測試及推論工作。

- 私有盤點保存容器、掛載、重啟政策、volume、socket 與套件清單。沒有發現容器掛載
  docker.sock。docker 群組仍有使用者，舊 finance 備份 timer 已停用，使用者 crontab
  未找到相關工作。其他管理員及 root 的私人排程仍須在正式移除前複核。
- Docker CE 29.4.3 與 containerd.io 2.2.3 應分別評估。K3s 使用
  /run/k3s/containerd/containerd.sock，需保留 NVIDIA Driver、Toolkit、RuntimeClass
  及 Device Plugin。真實 GPU 測試已確認轉錄、UI、資料庫和清理。
- PostgreSQL 與上傳資料在 pg-data-postgres-0 和 stt-uploads，均為 Bound。
  舊 Volume 以唯讀方式複製後隔離還原。正式庫合併前重新備份、隔離還原及重跑，
  第二次零新增。保留舊 Volume 和備份。舊上傳目錄為空。
- 未來先遷移其他使用者、排程及測試，逐一驗收還原。另排維護窗口停服務與 socket，
  驗證 K3s、GPU 及其他工作。若出現回歸，重新啟用原本的 socket 和 Engine，
  依原有重啟政策逐項恢復，保持舊 finance 寫入者停止。禁止直接 prune 或刪除資料目錄。
