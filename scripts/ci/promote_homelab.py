"""Promote one successful main build to the Flux deployment branch."""
import json
import yaml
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


def release_resources(state):
    overlay = Path(__file__).resolve().parents[2] / "k8s/overlays/homelab"
    rendered = subprocess.check_output(["kubectl", "kustomize", str(overlay)], text=True)
    objects = {(o["kind"], o["metadata"]["name"]): o for o in yaml.safe_load_all(rendered)
               if o and o["metadata"].get("namespace") == "finance"}
    resources = []
    configs = set()
    for service, release in sorted(state.items()):
        if service == "database":
            continue
        deployment, container = TARGETS[service]
        obj = objects["Deployment", deployment]
        pod = obj["spec"]["template"]["spec"]
        # Flux applies optional worker placement after rendering. The legacy
        # overlay assigns mutually exclusive roles to these two workloads.
        pod.get("nodeSelector", {}).pop("finance.node/role", None)
        if not pod.get("nodeSelector"):
            pod.pop("nodeSelector", None)
        c = next(c for c in pod["containers"] if c["name"] == container)
        c["image"] = f"ghcr.io/pei9564/ai-finance-platform/{service}@{release['digest']}"
        configs.update(src["configMapRef"]["name"] for src in c["envFrom"])
        if service == "stt-worker":
            obj["spec"]["strategy"] = {"type": "Recreate", "rollingUpdate": None}
        resources.append(obj)
    return [objects["ConfigMap", name] for name in sorted(configs)] + resources


def deployments(state):
    return [r for r in release_resources(state) if r["kind"] == "Deployment"]


def migration_files(state):
    release = state["database"]
    digest = release["digest"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Invalid migration digest")
    job = yaml.safe_load((Path(__file__).resolve().parents[2] / "k8s/gitops/job.yaml").read_text())
    job["metadata"]["name"] += "-" + release["source"][:16]
    pod = job["spec"]["template"]["spec"]
    pod["containers"][0]["image"] = "ghcr.io/pei9564/ai-finance-platform/database@" + digest
    return {"migration/job.json": job, "migration/kustomization.yaml": {
        "apiVersion": "kustomize.config.k8s.io/v1beta1",
        "kind": "Kustomization", "resources": ["job.json"]}}


def _read_digests(artifacts, expected):
    candidates = {}
    for target in expected:
        service = target["service"]
        if service not in TARGETS and service != "database":
            raise ValueError(f"Unexpected service: {service}")
        digest = (artifacts / f"digest-{service}" / "digest.txt").read_text().strip()
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid digest for {service}")
        candidates[service] = digest
    return candidates


def _advance_images(state, candidates, source):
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
    return state != before


def _release_tree(state):
    with TemporaryDirectory() as temp:
        index = {**os.environ, "GIT_INDEX_FILE": str(Path(temp) / "index")}
        files = {"release.json": state, **migration_files(state)}
        resources = release_resources(state)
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
        return git("write-tree", env=index)


def promote(artifacts, expected):
    candidates = _read_digests(artifacts, expected)
    source = git("rev-parse", "HEAD")
    git("fetch", "origin", "main")
    for _ in range(5):
        previous = git("ls-remote", "--heads", "origin", f"refs/heads/{BRANCH}")
        parent = previous.split()[0] if previous else None
        if parent:
            git("fetch", "origin", f"refs/heads/{BRANCH}")
        state = json.loads(git("show", f"{parent}:release.json")) if parent else {}
        if not _advance_images(state, candidates, source):
            return
        if state["database"]["source"] != source:
            raise RuntimeError("Stale promotion: rerun from current main")
        tree = _release_tree(state)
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
