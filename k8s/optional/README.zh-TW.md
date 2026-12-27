# 選配工具

[English](README.md) · **繁體中文**

此處的 Kustomize 資源需個別管理。Dashboard 請使用 [Headlamp Helm 套件](../helm/README.zh-TW.md)。

## Alert Monitor

監控只可讀取 finance-scraper-service Deployment，並經內部 DNS
存取 stt-ai-worker:8000 的 /metrics 和 /jobs。預設寫入日誌。需要外送時在
app-secrets 設定 ALERT_WEBHOOK_URL，變更後重啟 monitor。避免將網址寫入 Git。
```sh
kubectl diff -k k8s/optional/monitor
```

核對差異後安裝並查看日誌。

```sh
kubectl apply -k k8s/optional/monitor
kubectl -n finance logs -f deployment/finance-alert-monitor
```

僅在停用監控時移除資源。

```sh
kubectl delete -k k8s/optional/monitor
```

## 外部 vLLM

先在私人部署副本檢查 [Service 與端點](vllm-external/service.yaml)，替換範例位址。確認叢集能連到模型服務後，再設定 `VLLM_BASE_URL` 和 `VLLM_MODEL`。實際內網位址與金鑰請勿提交。
