"""Explicit, single-host real GPU acceptance through the STT browser UI."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

from scripts.common.kubectl import Kubectl, add_cluster_args
from scripts.validation.verify_deployment import ROOT, flux_revision, forward, guarded, request, require, verify


def gpu_pids(uid):
    output = subprocess.check_output(["nvidia-smi", "--query-compute-apps=pid",
                                      "--format=csv,noheader,nounits"], timeout=10, text=True)
    result = set()
    other = set()
    for pid in output.split():
        if pid.isdecimal():
            try:
                group = Path("/proc", pid, "cgroup").read_text().replace("_", "-")
            except FileNotFoundError:
                continue
            if uid in group:
                result.add(pid)
            else:
                other.add(pid)
    require(result, "run on the GPU node: no CUDA process for the worker pod")
    require(not other, "another CUDA workload is running")
    return result


def peak_sm(lines, pids):
    values = []
    for line in lines:
        fields = line.split()
        if len(fields) >= 4 and fields[1] in pids and fields[2] == "C" and fields[3].isdigit():
            values.append(int(fields[3]))
    return max(values, default=0)


def db_check(k, jid, tid, topic, digest, deleted=False):
    require(re.fullmatch("[0-9a-f]{12}", jid) and re.fullmatch("smoke-[0-9a-f]{32}", topic)
            and type(tid) is int and tid > 0 and re.fullmatch("[0-9a-f]{64}", digest), "invalid evidence")
    if deleted:
        query = f"""SELECT NOT EXISTS (SELECT FROM jobs WHERE id='{jid}')
                   AND NOT EXISTS (SELECT FROM transcripts WHERE id={tid});"""
    else:
        query = f"""SELECT count(*)=1 FROM jobs j JOIN transcripts t ON t.id=j.transcript_id
            WHERE j.id='{jid}' AND j.type='file' AND j.topic='{topic}' AND j.status='done'
            AND j.transcript_id={tid} AND j.started_at IS NOT NULL AND j.finished_at IS NOT NULL
            AND encode(sha256(convert_to(t.text,'UTF8')),'hex')='{digest}';"""
    result = k.run("-n", k.namespace, "exec", "-i", "postgres-0", "--", "sh", "-c",
                   'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
                   input="BEGIN READ ONLY; "+query+" COMMIT;")
    require(result.strip() == "t", "PostgreSQL evidence mismatch")


def owned(job, jid, topic):
    return (job.get("id") == jid and job.get("type") == "file" and job.get("topic") == topic
            and re.fullmatch(r"smoke-[a-f0-9]{32}", topic))


def validate_text(text, ui_hash):
    require(hashlib.sha256(text.strip().encode()).hexdigest() == ui_hash, "UI and API disagree")
    words = set(re.findall("[a-z]+", text.lower()))
    hits = words.intersection({"financial", "report", "stock", "market", "computers", "software", "sales", "percent"})
    require(len(hits) >= 4, "too few expected keywords")
    return len(hits)


def worker_seconds(evidence):
    for line in evidence:
        match = re.search(r"status=done duration_seconds=([0-9.]+)", line)
        if match:
            return float(match[1])
    require(False, "missing completion log")


def smoke(k, base, pod, timeout):
    health = json.loads(request(base, "/health"))
    require(health["device"] == "cuda" and not health["queue_size"], "CUDA not configured or queue busy")
    require(json.loads(request(base, "/library?status=active"))["total"] == 0, "worker busy")
    pids = gpu_pids(pod["metadata"]["uid"])
    topic = "smoke-" + uuid.uuid4().hex
    print("CUDA process mapped; submitting", topic, "model", health["model"], flush=True)
    started = time.monotonic()
    with tempfile.TemporaryFile(mode="w+") as samples:
        monitor = subprocess.Popen(["stdbuf", "-oL", "nvidia-smi", "pmon", "-s", "u"],
                                   stdout=samples, stderr=subprocess.DEVNULL)
        try:
            browser = subprocess.run(["node", ROOT/"e2e/smoke-upload.cjs", base, topic,
                                      ROOT/"scripts/validation/fixtures/market.wav", str(timeout)],
                                     capture_output=True, text=True, timeout=timeout+60)
            time.sleep(1.2)
        finally:
            monitor.terminate()
            monitor.wait(timeout=5)
        samples.seek(0)
        peak = peak_sm(samples, pids)
    lines = browser.stdout.splitlines()
    require(lines, "no upload receipt; check Playwright and port-forward")
    receipt = json.loads(lines[0])
    jid = receipt["job_id"]
    require(re.fullmatch("[0-9a-f]{12}", jid), "invalid job id")
    print("job_id", jid, "accepted", receipt["status"], "elapsed_s", round(time.monotonic()-started, 2),
          "worker_SM_peak_pct", peak, flush=True)
    path = "/job/" + jid
    job = json.loads(request(base, path))
    require(owned(job, jid, topic), "unexpected job identity; no cleanup")
    tid = job.get("transcript_id")
    require(job["status"] in ("done", "error"), "job still active; retained for inspection")
    digest = hashlib.sha256((job.get("text") or "").encode()).hexdigest()
    try:
        require(job["status"] == "done", "worker failed: "+str(job.get("error_code")))
        require(browser.returncode == 0 and len(lines) == 2, "UI did not show transcript")
        hits = validate_text(job["text"], json.loads(lines[1])["hash"])
        db_check(k, jid, tid, topic, digest)
        logs = k.run("-n", k.namespace, "logs", pod["metadata"]["name"], "-c", "stt",
                     "--since="+str(timeout+120)+"s")
        evidence = [line for line in logs.splitlines() if "job_id="+jid in line]
        for marker in ("event=job_started", "stage=transcribing", "stage=saving"):
            require(any(marker in line for line in evidence), "missing worker log: "+marker)
        print("Worker duration_s", round(worker_seconds(evidence), 3), flush=True)
        require(peak > 0 and not any(re.search("out of memory|oom|fallback", line, re.I)
                                     for line in evidence), "GPU activity unconfirmed or worker warning")
        print("worker started -> transcribing -> saving -> done; UI/API/PostgreSQL match; keywords", hits)
    finally:
        current = json.loads(request(base, path))
        require(owned(current, jid, topic) and current["status"] == job["status"]
                and current.get("transcript_id") == tid, "job changed; no cleanup")
        result = json.loads(request(base, path, "DELETE"))
        require(result["deleted"] == jid and result.get("transcript_deleted") == tid, "cleanup failed")
        if tid:
            db_check(k, jid, tid, topic, digest, deleted=True)
        print("test job cleanup PASS")


def main():
    parser = argparse.ArgumentParser()
    add_cluster_args(parser)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--submit", action="store_true", required=True)
    args = parser.parse_args()
    require(30 <= args.timeout <= 600, "timeout range: 30-600 seconds")
    k = Kubectl(args)
    sha, pod = verify(k)
    with forward(k, pod["metadata"]["name"], 8000) as base:
        smoke(k, base, pod, args.timeout)
    require(flux_revision(k) == sha, "release changed during smoke")
    print("GPU SMOKE PASS", sha)


if __name__ == "__main__":
    guarded(main)
