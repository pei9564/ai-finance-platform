"""Promote one successful main build to the Flux deployment branch."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

BRANCH = "deploy/homelab"
TARGETS = {
    "scraper": ("finance-scraper-service", "scraper"),
    "stt-worker": ("stt-ai-worker", "stt"),
}


def git(*args, **kwargs):
    return subprocess.check_output(["git", *args], text=True, **kwargs).strip()


def deployments(state):
    resources = []
    for service, release in sorted(state.items()):
        deployment, container = TARGETS[service]
        labels = {"app": container}
        spec = {
            "selector": {"matchLabels": labels},
            "template": {
                "metadata": {"labels": labels},
                "spec": {"containers": [{
                    "name": container,
                    "image": f"ghcr.io/pei9564/ai-finance-platform/{service}@{release['digest']}",
                }]},
            },
        }
        if service == "stt-worker":
            spec["strategy"] = {"type": "Recreate", "rollingUpdate": None}
        resources.append({
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {"name": deployment, "namespace": "finance"},
            "spec": spec,
        })
    return resources


def promote(artifacts, expected):
    candidates = {}
    for target in expected:
        service = target["service"]
        if service not in TARGETS:
            raise ValueError(f"Unexpected service: {service}")
        digest = (artifacts / f"digest-{service}" / "digest.txt").read_text().strip()
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid digest for {service}")
        candidates[service] = digest

    source = git("rev-parse", "HEAD")
    git("fetch", "origin", "main")
    for _ in range(5):
        previous = git("ls-remote", "--heads", "origin", f"refs/heads/{BRANCH}")
        parent = previous.split()[0] if previous else None
        if parent:
            git("fetch", "origin", f"refs/heads/{BRANCH}")
        state = json.loads(git("show", f"{parent}:release.json")) if parent else {}
        before = state.copy()
        for service, digest in candidates.items():
            current = state.get(service)
            if current:
                ancestry = subprocess.run(
                    ["git", "merge-base", "--is-ancestor", source, current["source"]],
                    check=False,
                ).returncode
                if ancestry == 0:
                    continue
                if ancestry != 1:
                    raise RuntimeError(f"Could not verify release ancestry for {service}")
            state[service] = {"digest": digest, "source": source}
        if state == before:
            return

        with TemporaryDirectory() as temp:
            index = {**os.environ, "GIT_INDEX_FILE": str(Path(temp) / "index")}
            files = {"release.json": state}
            resources = deployments(state)
            names = [item["metadata"]["name"] + ".json" for item in resources]
            files.update(zip(names, resources))
            files["kustomization.yaml"] = {
                "apiVersion": "kustomize.config.k8s.io/v1beta1",
                "kind": "Kustomization",
                "resources": names,
            }
            for name, content in files.items():
                blob = git("hash-object", "-w", "--stdin", input=json.dumps(content, indent=2) + "\n")
                git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}", env=index)
            tree = git("write-tree", env=index)
        parents = ["-p", parent] if parent else []
        commit = git("-c", "user.name=github-actions[bot]", "-c",
                     "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                     "commit-tree", tree, *parents, "-m", f"Deploy {source[:12]} to homelab")
        result = subprocess.run(["git", "push", "origin", f"{commit}:refs/heads/{BRANCH}"], check=False)
        if result.returncode == 0:
            return
    raise RuntimeError("Could not update homelab deployment branch")


if __name__ == "__main__":
    promote(Path(sys.argv[1]), json.loads(os.environ["EXPECTED_IMAGES"]))
