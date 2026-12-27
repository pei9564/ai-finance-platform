# 自動化工具

[English](README.md) · **繁體中文**

從 repo 根目錄執行 `make help` 查看操作入口。Python 工具使用模組路徑，例如 `python3 -m scripts.k8s.doctor --help`。叢集版本需求見 [k8s/requirements.yaml](../k8s/requirements.yaml)。

## 選擇操作

- **離線**　`make k8s-check` 渲染設定。第二節點的排程預覽由 [placement.py](k8s/placement.py) 提供給 Flux 工具使用。
- **唯讀**　`make flux-status`、`make k8s-verify` 檢查現有叢集。
- **變更叢集**　[初始化](../k8s/README.zh-TW.md) 與 [Flux 同步](../k8s/gitops/README.zh-TW.md) 前先核對 `make k8s-target`。
- **提交測試任務**　`make k8s-smoke-stt` 使用正式 GPU。先確認任務閒置與可用記憶體。

## 模組與呼叫端

| 目錄 | 模組 | 呼叫端與用途 |
|---|---|---|
| [ci](ci/) | changes | Platform CI 依檔案差異選擇映像與 E2E |
| [ci](ci/) | promote_homelab、rollback_homelab | 發布與手動回滾工作流程更新 deploy/homelab |
| [k8s](k8s/) | bootstrap、doctor | `make k8s-bootstrap` 初始化資源，`make k8s-doctor` 檢查叢集 |
| [k8s](k8s/) | flux、helm、placement | `make doctor`、Flux 安裝與預覽、Helm Controller 和套件管理 |
| [ops](ops/) | backup | [備份與還原](../docs/backup-and-restore.md)，操作前先確認目標叢集 |
| [validation](validation/) | check_images、verify_deployment | `make k8s-check` 離線驗證映像，`make k8s-verify` 唯讀驗收線上部署 |
| [validation](validation/) | capacity_guard、smoke_test_stt | E2E 與 GPU 測試共用記憶體檢查及執行鎖。[GPU 驗收](../docs/gpu-smoke.md) 會提交 fixtures 中的音檔 |
| [common](common/) | kubectl | 共用 kubectl 參數與命令封裝 |

## 修改後如何驗證

```sh
python3 -m unittest discover -s tests
make k8s-check
```

GitHub Actions 也會在臨時 K3s 叢集演練部分 Makefile 操作。異動工具路徑時請同步檢查 Makefile、工作流程的觸發路徑、模組匯入與測試。

單獨修改發布工具或 ci.yml 不會重建應用映像。修改共用程式或 build-image.yml 會觸發全量建置。需要手動全量建置時，先核對 Platform CI 的發布條件。
