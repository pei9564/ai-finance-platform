#!/usr/bin/env bash
# ASUS only. No tokens or secret values are printed.
set -euo pipefail
cd "$(dirname "$0")/.."
sudo -v
export KUBECTL='sudo k3s kubectl'
unset KUBE_CONFIG KUBECONFIG KUBE_CONTEXT
k() { sudo k3s kubectl "$@"; }
app() { k -n finance "$@"; }
flux() { k -n flux-system "$@"; }
test "$(k get nodes -o name)" = node/penny-asus || { echo 'Unexpected cluster'; exit 1; }
free -h
awk '/^MemAvailable:/ {ok=($2 >= 4194304)} END {exit !ok}' /proc/meminfo ||
  { echo 'Stop: less than 4 GiB available'; exit 1; }
app get deployments
flux get gitrepositories.source.toolkit.fluxcd.io,kustomizations.kustomize.toolkit.fluxcd.io
for resource in gitrepositories.source.toolkit.fluxcd.io/finance-homelab kustomizations.kustomize.toolkit.fluxcd.io/{finance-schema,finance-homelab}; do
  flux wait --for=condition=Ready "$resource" --timeout=30s
done
git fetch -q origin main
git diff --exit-code FETCH_HEAD -- k8s/helm scripts/helm_infra.py >/dev/null ||
  { echo 'Stop: local Helm files differ from main'; exit 1; }
make helm-install
make helm-check
if [[ ${1:-} != --apply ]]; then
  echo 'Controller ready. Pass --apply to switch dashboards.'
  exit 0
fi
old=deployment/finance-headlamp
new=deployment/infra-headlamp
replicas=$(app get "$old" -o jsonpath='{.spec.replicas}')
if [[ "$replicas" == 1 ]]; then
  test -z "$(app get "$new" --ignore-not-found -o name)" || { echo 'Both dashboards exist. Inspect manually.'; exit 1; }
  echo 'Stopping old dashboard only'
  app scale "$old" --current-replicas=1 --replicas=0
  app rollout status "$old" --timeout=90s
elif [[ "$replicas" != 0 ]]; then
  echo 'Unexpected legacy replicas'
  exit 1
fi
for i in {1..45}; do
  if [[ -z "$(app get pods -l app.kubernetes.io/name=finance-headlamp -o name)" ]]; then break; fi
  sleep 2
done
remaining=$(app get pods -l app.kubernetes.io/name=finance-headlamp -o name)
test -z "$remaining" || { echo 'Old dashboard still terminating'; exit 1; }
trap 'echo "Check make helm-status and k8s/helm/README.md before restoring the old dashboard."' ERR
make helm-headlamp
app rollout status "$new" --timeout=120s
viewer=system:serviceaccount:finance:dashboard-viewer
k get nodes --as="$viewer"
app get deployments --as="$viewer"
for action in "get secrets" "create pods"; do
  answer=$(app auth can-i $action --as="$viewer" || true)
  test "$answer" = no
done
app get service infra-headlamp
echo 'PASS Headlamp ready. Viewer can list nodes and finance deployments.'
