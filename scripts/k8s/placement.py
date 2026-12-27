"""Preview the optional Flux Scraper placement without touching a cluster."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import yaml

PATCH = Path(__file__).resolve().parents[2] / "k8s/gitops/scraper-worker.yaml"
WORKER_PATCHES = yaml.safe_load(PATCH.read_text())["spec"]["patches"]


def render_placement(objects, patches):
    if not patches:
        return objects
    if patches != WORKER_PATCHES:
        raise ValueError("Unreviewed application patches. Inspect Flux before continuing.")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "apps.yaml").write_text(yaml.safe_dump_all(objects))
        (root / "kustomization.yaml").write_text(json.dumps({
            "apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization",
            "resources": ["apps.yaml"], "patches": patches,
        }))
        output = subprocess.check_output(
            ["kubectl", "kustomize", directory], text=True,
            env={**os.environ, "KUBECONFIG": os.devnull},
        )
    return list(yaml.safe_load_all(output))
