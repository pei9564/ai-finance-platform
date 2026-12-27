# Optional resources

**English** · [繁體中文](README.zh-TW.md)

Manage these Kustomize resources individually. Use the [Headlamp chart](../helm/README.md) for the dashboard.

## Alert Monitor

The monitor can read the `finance-scraper-service` Deployment and calls `/metrics` and `/jobs` on `stt-ai-worker:8000` through cluster DNS. It logs by default. For external alerts, set `ALERT_WEBHOOK_URL` in `app-secrets` and restart the monitor. Keep the URL private.

```sh
kubectl diff -k k8s/optional/monitor
```

Review the diff before installing and following logs.

```sh
kubectl apply -k k8s/optional/monitor
kubectl -n finance logs -f deployment/finance-alert-monitor
```

Remove these resources only when retiring monitoring.

```sh
kubectl delete -k k8s/optional/monitor
```

## External vLLM

Replace example addresses in a private copy of the [Service and endpoints](vllm-external/service.yaml). Verify connectivity from the cluster before configuring `VLLM_BASE_URL` and `VLLM_MODEL`. Keep private addresses and credentials out of Git.
