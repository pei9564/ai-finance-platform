# 選配工具

兩個目錄獨立渲染，僅排程至 Linux。先確認目前 context 與 finance namespace。
已有 finance-headlamp 時先查現行 ServiceAccount、參數與綁定。舊版 headlamp-local
會借用服務帳戶，這裡不移植代理、不沿用舊 reader。請先審核 diff，
尤其是舊 ClusterRoleBinding 及使用它的其他工具。新版不會自動清除舊權限。

```sh
kubectl -n finance get deploy finance-headlamp --ignore-not-found
kubectl diff -k k8s/optional/headlamp
kubectl apply -k k8s/optional/headlamp
kubectl -n finance rollout status deployment/finance-headlamp
kubectl -n finance get deployments --as=system:serviceaccount:finance:finance-headlamp-viewer -o name
kubectl -n finance auth can-i get secrets --as=system:serviceaccount:finance:finance-headlamp-viewer
kubectl -n finance create token finance-headlamp-viewer --duration=10m
kubectl -n finance port-forward --address=127.0.0.1 service/finance-headlamp 4466:80
```

預期可列出兩個 Deployment，Secrets 回答 no。只在本機開啟 http://127.0.0.1:4466
並貼上短效 token，選擇 finance。叢集全域、日誌和寫入功能受限。不要分享 token。
Ctrl+C 結束轉發。僅對本目錄安裝的實例使用
`kubectl delete -k k8s/optional/headlamp`。

監控只可讀取 finance-scraper-service Deployment，並經內部 DNS
存取 stt-ai-worker:8000 的 /metrics 和 /jobs。預設寫入日誌。需要外送時在
app-secrets 設定 ALERT_WEBHOOK_URL，變更後重啟 monitor。避免將網址寫入 Git。
```sh
kubectl diff -k k8s/optional/monitor
kubectl apply -k k8s/optional/monitor
kubectl -n finance logs -f deployment/finance-alert-monitor
kubectl delete -k k8s/optional/monitor
```
