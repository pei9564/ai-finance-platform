# 選配工具

Dashboard 請使用 [Headlamp Helm 套件](../helm/README.md)。

## Alert Monitor

監控只可讀取 finance-scraper-service Deployment，並經內部 DNS
存取 stt-ai-worker:8000 的 /metrics 和 /jobs。預設寫入日誌。需要外送時在
app-secrets 設定 ALERT_WEBHOOK_URL，變更後重啟 monitor。避免將網址寫入 Git。
```sh
kubectl diff -k k8s/optional/monitor
kubectl apply -k k8s/optional/monitor
kubectl -n finance logs -f deployment/finance-alert-monitor
kubectl delete -k k8s/optional/monitor
```
