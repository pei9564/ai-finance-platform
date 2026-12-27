"""Read-only checks for the finance Flux deployment."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import re
import selectors
import subprocess
import urllib.request

from scripts.common.kubectl import Kubectl, add_cluster_args

ROOT = Path(__file__).resolve().parents[2]
SERVICES = {
    "scraper": ("finance-scraper-service", "scraper", 8080),
    "stt-worker": ("stt-ai-worker", "stt", 8000),
}


class CheckFailed(Exception):
    pass


def require(ok, message):
    if not ok:
        raise CheckFailed(message)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, timeout=45,
                                   stderr=subprocess.DEVNULL, text=True).strip()


def ready(obj):
    return any(c["type"] == "Ready" and c["status"] == "True"
               for c in obj.get("status", {}).get("conditions", []))


def flux_revision(k):
    def read(resource, name):
        obj = json.loads(k.run("-n", "flux-system", "get", resource, name, "-o", "json"))
        label = resource.split(".")[0] + "/" + name
        require(not obj["spec"].get("suspend"), label + " suspended")
        conditions = obj.get("status", {}).get("conditions", [])
        condition = next((c for c in conditions if c["type"] == "Ready"), {})
        reason = condition.get("reason", "Pending")
        require(ready(obj), f"{label} not Ready ({reason}). Inspect make flux-status.")
        return obj

    name = "finance-homelab"
    src = read("gitrepositories.source.toolkit.fluxcd.io", name)
    revision = src["status"]["artifact"]["revision"]
    require(re.fullmatch(r"deploy/homelab@sha1:[a-f0-9]{40}", revision), "unexpected source")
    for target in ("finance-schema", name):
        obj = read("kustomizations.kustomize.toolkit.fluxcd.io", target)
        require(obj["status"]["lastAppliedRevision"] == revision, target + " revision mismatch")
        if target == name:
            require(any(d["name"] == "finance-schema" for d in obj["spec"].get("dependsOn", [])),
                    "missing migration dependency")
    return revision.split(":")[-1]


@contextmanager
def forward(k, pod, port):
    cmd = k.command + ["-n", k.namespace, "port-forward", "--address=127.0.0.1",
                       "pod/" + pod, ":" + str(port)]
    with subprocess.Popen(cmd, env=k.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                require(selector.select(15), "port-forward timeout")
                match = re.match(r"Forwarding from 127.0.0.1:(\d+)", proc.stdout.readline())
                require(match, "port-forward failed")
            yield "http://127.0.0.1:" + match[1]
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def request(base, path, method="GET"):
    req = urllib.request.Request(base + path, method=method)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=15) as r:
        return r.read().decode()


def check_service(k, service, digest):
    name, container, port = SERVICES[service]
    print("Checking", name, flush=True)
    obj = k.get("deployment", name)
    status = obj["status"]
    require(status["observedGeneration"] == obj["metadata"]["generation"] and
            obj["spec"]["replicas"] == 1 and all(status.get(key) == 1 for key in
            ("availableReplicas", "updatedReplicas", "readyReplicas")), name + " rollout incomplete")
    image = f"ghcr.io/pei9564/ai-finance-platform/{service}@{digest}"
    containers = obj["spec"]["template"]["spec"]["containers"]
    require(any(c["name"] == container and c["image"] == image for c in containers), "deployment digest")
    pods = json.loads(k.run("-n", k.namespace, "get", "pods", "-l", "app="+container, "-o", "json"))
    active = [p for p in pods["items"] if not p["metadata"].get("deletionTimestamp")
              and p["status"]["phase"] not in ("Failed", "Succeeded")]
    require(len(active) == 1 and ready(active[0]), name + " pod not ready")
    pod = active[0]
    cs = next(c for c in pod["status"]["containerStatuses"] if c["name"] == container)
    require(cs["ready"] and cs["imageID"].split("@")[-1] == digest, name + " running digest")
    slices = json.loads(k.run("-n", k.namespace, "get", "endpointslices", "-l",
                              "kubernetes.io/service-name="+name, "-o", "json"))
    serving = {ep.get("targetRef", {}).get("uid") for sl in slices["items"] for ep in sl["endpoints"]
               if ep.get("conditions", {}).get("ready") is not False or ep.get("conditions", {}).get("serving")}
    require(serving == {pod["metadata"]["uid"]}, name + " endpoint mismatch")
    with forward(k, pod["metadata"]["name"], port) as base:
        json.loads(request(base, "/readyz"))
        routes = json.loads(request(base, "/openapi.json"))["paths"]
        expected = ("/api/tracking", "/api/briefing", "/api/run-monthly", "/api/collections/releases") if service == "scraper" else ("/transcribe_file", "/job/{job_id}")
        require(all(path in routes for path in expected), name + " API routes")
        if service == "scraper":
            for path, marker in (("/", "/tracking/sources"), ("/tracking", "/api/briefing"),
                                 ("/tracking/sources", "/api/tracking"), ("/assets/workspace.css", "--workspace-font"),
                                 ("/metrics", "finance_http_requests_total")):
                require(marker in request(base, path), "page failed: "+path)
            for path in ("/api/reading-categories", "/api/diagnostics", "/api/monthly-status", "/api/releases-status"):
                json.loads(request(base, path))
        else:
            require('id="submit-file"' in request(base, "/"), "STT upload form")
    print(name, digest, "rollout, imageID, endpoint and API PASS", flush=True)
    return pod


def verify(k):
    sha = flux_revision(k)
    git("fetch", "-q", "origin", "refs/heads/deploy/homelab")
    require(git("rev-parse", "FETCH_HEAD") == sha, "Flux behind deployment branch")
    state = json.loads(git("show", sha+":release.json"))
    job = json.loads(git("show", sha+":migration/job.json"))
    live = k.get("job", job["metadata"]["name"])
    require(live["status"].get("succeeded") == 1 and
            live["spec"]["template"]["spec"]["containers"][0]["image"] ==
            "ghcr.io/pei9564/ai-finance-platform/database@" + state["database"]["digest"], "migration Job")
    print("Flux and Job PASS", sha, flush=True)
    pods = {s: check_service(k, s, state[s]["digest"]) for s in SERVICES}
    require(sha == flux_revision(k), "deployment changed")
    return sha, pods["stt-worker"]


def main():
    parser = argparse.ArgumentParser()
    add_cluster_args(parser)
    verify(Kubectl(parser.parse_args()))
    print("READ-ONLY PASS")


def guarded(fn):
    try:
        fn()
    except Exception as exc:
        raise SystemExit("FAIL: " + (str(exc) if isinstance(exc, CheckFailed) else type(exc).__name__)) from None


if __name__ == "__main__":
    guarded(main)
