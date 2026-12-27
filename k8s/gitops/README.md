# Homelab GitOps

main → CI → GHCR → deploy/homelab → Flux → K3s。發布時 CI 將 digest 與來源 SHA
寫入 release.json。單服務發布保留另一服務的版本。finance-schema 先執行 migration/
中的 Alembic Job，finance-homelab 依賴前者，管理兩個完整 Deployment 和帶 hash 的
ConfigMap。手動修改環境變數、映像或掛載可能在下次同步時被取代。
PostgreSQL、Redis、Services、PVC、Secrets、監控和 Flux 本身各自管理。

## 首次安裝

依[初始化流程](../README.md)準備基礎資源。在叢集管理端執行 make doctor PHASE=pre。
ROLE=server 是預設，ROLE=gpu 在 GPU 主機加驗驅動和 Toolkit，ROLE=cpu-agent
只做 API 與用戶端版本檢查。Agent 加入不重裝 Flux。PHASE=post 會在管理端檢查
Flux CRD、控制器、權限、revision、儲存與 Secret 鍵名。權限不足時先確認
make k8s-target、kubectl auth can-i 和 namespace，避免分享憑證或完整日誌。

```sh
make flux-install
make flux-check
make flux-preview
make flux-enable
```

安裝只建立 source-controller 和 kustomize-controller，既有安裝僅檢查。
使用與 requirements.yaml 相同的 Flux CLI。既有版本不同時先匯出現行 controller
設定、確認相容性與維護窗口，在測試叢集驗證候選版本。更新版本表後用
`flux install --export --components=source-controller,kustomize-controller --version=<version>`
產生清單，檢查 kubectl diff，確認 CRD 與 RBAC 變更後再 server-side apply。
失敗時保留 CRD 和叢集資源，檢查 rollout 及事件，確認相容才重新套用前版控制器清單。

啟用會寫入資料庫。先備份並隔離演練。預覽對照 origin 部署分支完整模板、
selector、容器、STT Recreate、映像差異及 server dry run。遇到漂移先檢查 Git 版本，
不可強制覆蓋。啟用依序建立 homelab.yaml 中缺少的來源、schema、apps，
保留已存在的設定與暫停狀態。兩項 Ready 後核對 revision、Job、映像和 API。

## 維護與驗收

```sh
make flux-status
make flux-reconcile
make k8s-verify
make k8s-smoke-stt
```

先等待同步完成。最後一步會用 Chromium 提交真實音檔並清理，需要 Node、e2e 目錄的
npm ci 和 npx playwright install chromium。先確認 GPU 空閒且無其他工作。
make flux-suspend 依序暫停應用與 schema，保留服務、資料、來源同步和 Git 發布。
作業完成後先檢查最新 release，再 make flux-resume，接著重新驗收。
若 migration 失敗，保留依賴，查 finance-schema conditions 及 Job，修正原因並以新 commit
發布新的 Job。不要刪除 PVC。回退應用映像不會反向執行 Alembic。

## 回滾應用版本

1. 先確認沒有進行中的工作。用 make flux-suspend 暫停兩項同步。暫停期間 CI 仍會發布。
2. 執行 `git fetch origin deploy/homelab` 和 `git log --format='%H %s' origin/deploy/homelab`。
   在 Actions 的 Rollback homelab 選 main，expected 填最新部署 SHA，target 填歷史部署 SHA，
   兩者均為 40 位。保留 apply 關閉並檢查兩服務 digest、GHCR 可用性和設定相容性。
3. 再用相同輸入開啟 apply。新 commit 只替換應用映像和來源紀錄，保留 ConfigMap、
   Job 和資料庫版本。僅接受移除執行期 DDL 後且 migration 目錄相同的版本。
   若有人搶先發布，重新預覽，禁止強推。
4. 核對遠端 HEAD 仍為新 commit 後執行 make flux-resume、make flux-reconcile 和
   make flux-status，等待兩個 revision 一致，再執行 make k8s-verify。確認資源足夠才跑 GPU smoke。
   要恢復原版可對原 expected 重新預覽回滾。後續由新的 main 發布接續，單服務發布只更新該服務。
