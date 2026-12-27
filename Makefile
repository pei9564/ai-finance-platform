.DEFAULT_GOAL := help
ROOT := $(shell cd "$$(dirname "$(MAKEFILE_LIST)")" && pwd -P)
KUBECTL ?= kubectl
# Honor exported KUBECONFIG; otherwise prefer the user's readable K3s copy.
KUBE_CONFIG ?= $(if $(KUBECONFIG),$(KUBECONFIG),$(wildcard $(HOME)/.kube/finance-k3s.yaml))
KUBE_CONTEXT ?=
K8S_OVERLAY ?= homelab
K8S_DIR := $(ROOT)/k8s/overlays/$(K8S_OVERLAY)
K8S_NAMESPACE := finance
GPU_ADDON_DIR := $(ROOT)/k8s/addons/nvidia-device-plugin
K8S_APP ?= finance-scraper-service
PYTHON ?= python3
TEST_GUARD := $(PYTHON) "$(ROOT)/scripts/test_capacity.py"
BACKUP_DIR ?= $(ROOT)/backups/$(shell date -u +%Y%m%dT%H%M%SZ)
BACKUP_SOURCE ?=
RESTORE_REPLACE ?= 0
CLUSTER_ARGS := --kubectl "$(KUBECTL)" --kubeconfig "$(KUBE_CONFIG)" --context "$(KUBE_CONTEXT)" --namespace "$(K8S_NAMESPACE)"
KUBE := $(if $(KUBE_CONFIG),KUBECONFIG="$(KUBE_CONFIG)") $(KUBECTL) $(if $(KUBE_CONTEXT),--context "$(KUBE_CONTEXT)")
.PHONY: help e2e e2e-setup
help:
	@printf '%s\n' \
	  'make e2e-setup / e2e       Install / run Playwright tests' \
	  'make k8s-verify            Read-only Flux, deployment and HTTP checks' \
	  'make k8s-smoke-stt         Submit and clean up one real GPU job via Chromium' \
	  'make k8s-init              Create missing finance namespace and STT uploads PVC' \
	  'make k8s-render            Render homelab manifests (K8S_OVERLAY=cpu supported)' \
	  'make k8s-check             Check both Kustomize overlays without a cluster' \
	  'make k8s-bootstrap         Create missing infrastructure before Flux (k8s-deploy alias)' \
	  'make flux-status / flux-reconcile   Inspect or request GitOps sync' \
	  'make flux-suspend / flux-resume     Pause or resume apps and schema' \
	  'make k8s-target            Show context/API server (KUBE_CONFIG=/path supported)' \
	  'make doctor PHASE=pre ROLE=gpu  Check versions (post after GitOps)' \
	  'make helm-install / helm-check  Add or verify Flux Helm support' \
	  'make helm-status                Show infrastructure releases' \
	  'make helm-{headlamp,monitoring,gpu}  Opt in separately after migration review' \
	  'make flux-install / flux-check  Install once per cluster and inspect RBAC' \
	  'make flux-preview / flux-enable Review then activate schema and services' \
	  'make k8s-doctor            Check nodes, GPU, Secrets and storage (read-only)' \
	  'make k8s-gpu-render        Preview the pinned NVIDIA device plugin' \
	  'make k8s-gpu-install       Install the GPU plugin after runtime setup' \
	  'make k8s-status            Show pods, services and persistent volumes' \
	  'make k8s-logs              Follow app logs (K8S_APP=stt-ai-worker supported)' \
	  'make k8s-forward           Open scraper on localhost:8080' \
	  'make k8s-backup            Pause apps, back up DB/uploads, then resume' \
	  'make k8s-restore           Restore BACKUP_SOURCE (RESTORE_REPLACE=1 to replace)'

e2e-setup:
	@cd "$(ROOT)/e2e" && npm ci && uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements.lock && npx playwright install --with-deps chromium

e2e:
	@cd "$(ROOT)/e2e" && $(TEST_GUARD) npm test

.PHONY: k8s-render k8s-check k8s-target k8s-diff k8s-deploy k8s-status k8s-logs k8s-forward
k8s-render:
	@KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(K8S_DIR)"

k8s-check:
	@set -e; for d in headlamp monitoring gpu; do KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(ROOT)/k8s/helm/$$d" >/dev/null; done
	@KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(ROOT)/k8s/optional/monitor" >/dev/null
	@KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(ROOT)/k8s/optional/headlamp" >/dev/null
	@KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(ROOT)/k8s/overlays/homelab" > /dev/null
	@KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(ROOT)/k8s/overlays/cpu" > /dev/null
	@KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(ROOT)/k8s/optional/vllm-external" > /dev/null
	@KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(GPU_ADDON_DIR)" > /dev/null
	@$(PYTHON) "$(ROOT)/scripts/check_images.py" --kubectl "$(KUBECTL)" --root "$(ROOT)"
	@printf '%s\n' 'Kustomize configurations render successfully (offline check).'

k8s-target:
	@$(KUBE) config view --minify -o 'jsonpath=Context: {.contexts[0].name}{"\n"}API server: {.clusters[0].cluster.server}{"\n"}'
	@printf '%s\n' 'Overlay: $(K8S_OVERLAY) / Namespace: $(K8S_NAMESPACE)'

.PHONY: k8s-init
k8s-init: k8s-target
	@set -eu; for file in namespace stt-uploads; do \
	  manifest="$(ROOT)/k8s/base/$$file.yaml"; \
	  existing=$$($(KUBE) get -f "$$manifest" --ignore-not-found -o name); \
	  if [ -z "$$existing" ]; then $(KUBE) create -f "$$manifest"; \
	  else echo "Keeping $$existing"; fi; \
	done
	@$(KUBE) -n finance get pvc stt-uploads

k8s-diff: k8s-target
	@$(KUBE) diff -k "$(K8S_DIR)"

.PHONY: k8s-bootstrap flux-status flux-reconcile flux-suspend flux-resume
k8s-deploy: k8s-bootstrap
k8s-bootstrap: k8s-target
	@$(PYTHON) "$(ROOT)/scripts/bootstrap.py" $(CLUSTER_ARGS)

FLUX_K := $(KUBE) -n flux-system
KS := kustomizations.kustomize.toolkit.fluxcd.io
SRC := gitrepositories.source.toolkit.fluxcd.io
flux-status: k8s-target
	@$(FLUX_K) get $(SRC) finance-homelab
	@$(FLUX_K) get $(KS) finance-schema finance-homelab

flux-reconcile: k8s-target
	@set -eu; for obj in $(SRC)/finance-homelab $(KS)/finance-schema $(KS)/finance-homelab; do \
	  $(FLUX_K) annotate --overwrite "$$obj" reconcile.fluxcd.io/requestedAt="$$(date -u +%s%N)"; done

flux-suspend flux-resume: k8s-target
	@set -eu; for obj in $(if $(filter flux-suspend,$@),finance-homelab finance-schema,finance-schema finance-homelab); do \
	  $(FLUX_K) patch $(KS) "$$obj" --type=merge -p '{"spec":{"suspend":$(if $(filter flux-suspend,$@),true,false)}}'; done

k8s-status:
	@$(KUBE) -n $(K8S_NAMESPACE) get pods,services,pvc -o wide

k8s-logs:
	@$(KUBE) -n $(K8S_NAMESPACE) logs deployment/$(K8S_APP) --all-containers=true --tail=100 -f

k8s-forward:
	@$(KUBE) -n $(K8S_NAMESPACE) port-forward service/finance-scraper-service 8080:8080

.PHONY: k8s-doctor
k8s-doctor:
	@$(PYTHON) "$(ROOT)/scripts/k8s_doctor.py" $(CLUSTER_ARGS) --overlay "$(K8S_OVERLAY)"

.PHONY: k8s-gpu-render k8s-gpu-install
k8s-gpu-render:
	@KUBECONFIG=/dev/null $(KUBECTL) kustomize "$(GPU_ADDON_DIR)"

k8s-gpu-install: k8s-target
	@$(KUBE) get runtimeclass nvidia
	@nodes="$$( $(KUBE) get nodes -l finance.node/role=gpu -o name )"; test -n "$$nodes" || { printf '%s\n' 'No GPU-labeled node found.' >&2; exit 1; }
	@$(KUBE) apply -k "$(GPU_ADDON_DIR)"
	@$(KUBE) -n kube-system rollout status daemonset/nvidia-device-plugin-daemonset --timeout=180s

.PHONY: k8s-backup k8s-restore
k8s-backup:
	@$(PYTHON) "$(ROOT)/scripts/k8s_backup.py" $(CLUSTER_ARGS) --overlay "$(K8S_OVERLAY)" backup --directory "$(BACKUP_DIR)"

k8s-restore:
	@test -n "$(BACKUP_SOURCE)" || { printf '%s\n' 'Set BACKUP_SOURCE=/path/to/completed-backup.' >&2; exit 1; }
	@test "$(RESTORE_REPLACE)" = 0 -o "$(RESTORE_REPLACE)" = 1 || { printf '%s\n' 'RESTORE_REPLACE must be 0 or 1.' >&2; exit 1; }
	@$(PYTHON) "$(ROOT)/scripts/k8s_backup.py" $(CLUSTER_ARGS) --overlay "$(K8S_OVERLAY)" restore --directory "$(BACKUP_SOURCE)" $(if $(filter 1,$(RESTORE_REPLACE)),--replace-existing)

.PHONY: k8s-verify k8s-smoke-stt
k8s-verify: k8s-target
	$(PYTHON) "$(ROOT)/scripts/verify_deployment.py" $(CLUSTER_ARGS)

k8s-smoke-stt: k8s-target
	$(TEST_GUARD) $(PYTHON) "$(ROOT)/scripts/smoke_test_stt.py" $(CLUSTER_ARGS) --submit

ROLE ?= server
PHASE ?= post
.PHONY: doctor flux-install flux-check flux-preview flux-enable
doctor: k8s-target
	@$(PYTHON) "$(ROOT)/scripts/lifecycle.py" $(CLUSTER_ARGS) doctor --role "$(ROLE)" --phase "$(PHASE)"
	@if [ "$(PHASE)" = post ] && [ "$(ROLE)" != cpu-agent ]; then $(PYTHON) "$(ROOT)/scripts/k8s_doctor.py" $(CLUSTER_ARGS) --overlay "$(if $(filter gpu,$(ROLE)),homelab,cpu)"; fi

flux-install flux-check flux-preview flux-enable: k8s-target
	@$(PYTHON) "$(ROOT)/scripts/lifecycle.py" $(CLUSTER_ARGS) $(patsubst flux-%,%,$@)

.PHONY: helm-install helm-check helm-headlamp helm-monitoring helm-gpu helm-status
helm-install helm-check helm-headlamp helm-monitoring helm-gpu: k8s-target
	@$(PYTHON) "$(ROOT)/scripts/helm_infra.py" $(CLUSTER_ARGS) $(patsubst helm-%,%,$@)

helm-status: k8s-target
	@$(FLUX_K) get $(SRC),$(KS),helmrepositories.source.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io
