# K3s 部署文件

原本的單節點草稿已由以下文件取代：

- [K3s＋Tailscale 兩節點安裝](k3s-tailscale-setup.md)
- [Kustomize 應用部署、儲存與遷移](../k8s/README.md)

已由 Flux 接管的叢集依 [GitOps 說明](../k8s/gitops/README.md) 管理應用。
日常使用 [K3s 備份還原工具](backup-and-restore.md)。

## 舊版資料移轉

保留原 PostgreSQL 和 uploads volumes、模型快取與備份。舊版備份格式與 K3s 不同。
在隔離目錄使用最後一版舊工具檢查舊備份，不要對正式環境執行舊版還原指令。

```bash
git show 294bbf28f584cebd77ceb187c54253263e186213:scripts/compose_backup.py | python3 - verify --directory "$BACKUP_SOURCE"
```

核對備份日期、資料庫及音檔。先在隔離測試環境驗證還原，勿直接覆蓋正式資料庫。

先在隔離的 PostgreSQL 15 還原舊 dump，對照目前 Alembic 版本、
資料列和外鍵，重複演練合併。若舊工作參照 /data/uploads，同時核對檔案和權限。
目的端先備份，停寫後維持原始 ID，衝突中止。空白叢集請依
[復原流程](backup-and-restore.md) 準備零副本工作負載。
完成後檢查筆數、內容、序列與 job 關聯，恢復 GitOps 並驗收。
原 Volume 和舊備份保持離線，參見 [Engine 稽核](engine-audit.md)。
