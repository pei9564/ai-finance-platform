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

在目的叢集建立 namespace、Secrets 後，先在選定 overlay 的 `kustomization.yaml`
暫時加入以下設定，確保還原期間應用不會先啟動或恢復工作：

```yaml
replicas:
  - name: finance-scraper-service
    count: 0
  - name: stt-ai-worker
    count: 0
```

```bash
make k8s-diff
make k8s-deploy
kubectl -n finance rollout status statefulset/postgres --timeout=180s
kubectl -n finance cp "$BACKUP_SOURCE/postgres.dump" postgres-0:/tmp/finance_db.dump
```

以下還原會覆寫目的資料庫已有物件，只對預定的遷移目的 DB 執行：

```bash
kubectl -n finance exec postgres-0 -- sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists /tmp/finance_db.dump'
```

STT 未完成工作的來源可能指向 `/data/uploads`，所以 DB dump 之外，
也要在停機狀態備份／還原 Compose uploads volume 到 B 的 PVC，保留檔名與路徑。
請用暫時的維護 Pod（排到 B，掛載 stt-uploads PVC）完成還原，並確認檔案權限。
只還原 DB 不足以恢復上傳工作。

音訊與 DB 還原完成後，移除暫時的 `replicas` 設定，再執行 `make k8s-diff`／`make k8s-deploy`。
確認應用、舊資料與工作恢復正常後，才處理原有 Compose 資源。
