"""Poll the finance platform and report sustained failures independently of its pods."""

import json
import logging
import math
import os
from pathlib import Path
import re
import ssl
import time
from dataclasses import dataclass
from datetime import datetime
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener


LOG = logging.getLogger("finance-alerts")
SERVICE_ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")
SCRAPER = "finance-scraper-service"
STT = "stt-ai-worker"
POLL_SECONDS = 30


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP = build_opener(NoRedirect())


def read(request, opener=HTTP):
    with opener.open(request, timeout=5) as response:
        return response.read()


def scraper_unready(opener, namespace):
    token = (SERVICE_ACCOUNT / "token").read_text().strip()
    req = Request(
        f"https://kubernetes.default.svc/apis/apps/v1/namespaces/{namespace}/deployments/{SCRAPER}",
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        status = json.loads(read(req, opener)).get("status", {})
        return status.get("readyReplicas", 0) == 0
    except HTTPError as error:
        if error.code == 404:
            return True
        raise


def metric_value(metrics, name):
    match = re.search(rf'^{name}(?:\{{[^}}\n]*\}})?[ 	]+(\d+(?:\.0+)?)[ 	]*$',
                      metrics, re.MULTILINE)
    if match is None:
        raise ValueError("required metric missing")
    return int(float(match.group(1)))


def worker_unavailable(metrics):
    value = metric_value(metrics, "finance_worker_up")
    if value not in (0, 1):
        raise ValueError("invalid worker status")
    return value == 0


def queue_activity(payload):
    """Return whether the queue is non-empty and the latest successful completion."""
    count = payload["queue_size"]
    if type(count) is not int or count < 0:
        raise ValueError("invalid queue size")
    if count == 0:
        return False, None
    completions = []
    for job in payload["jobs"]:
        if job["status"] == "done" and job["finished_at"]:
            finished = datetime.fromisoformat(job["finished_at"])
            if finished.tzinfo is None:
                raise ValueError("completion timestamp missing time zone")
            completions.append(finished.timestamp())
    return True, max(completions, default=None)


@dataclass
class Alert:
    service: str
    code: str
    threshold: int
    since: float | None = None
    firing: bool = False
    delivered: bool = False

    def observe(self, condition, now, progress=None):
        if condition is None:
            if not self.firing:
                self.since = None
            return None
        if condition is False:
            was_firing = self.firing
            self.since, self.firing, self.delivered = None, False, False
            return "resolved" if was_firing else None
        if self.since is None:
            self.since = now
        if progress is not None and progress > self.since:
            was_firing = self.firing
            self.since, self.firing, self.delivered = min(progress, now), False, False
            if was_firing:
                return "resolved"
        if not self.firing and now - self.since >= self.threshold:
            self.firing = True
            return "firing"
        return None


def sample(label, reader, unavailable):
    try:
        value = reader()
    except (OSError, ValueError, KeyError, TypeError) as error:
        if label not in unavailable:
            LOG.warning("check unavailable check=%s error=%s", label, type(error).__name__)
            unavailable.add(label)
        return None
    if label in unavailable:
        LOG.info("check available again check=%s", label)
        unavailable.remove(label)
    return value


def notify(webhook, payload):
    req = Request(webhook, method="POST", data=json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json"})
    with HTTP.open(req, timeout=5):
        pass


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    namespace = os.environ["POD_NAMESPACE"]
    cluster = os.getenv("CLUSTER_NAME", "k3s")
    webhook = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if webhook and not webhook.startswith(("http://", "https://")):
        LOG.warning("invalid webhook scheme; alerts will be logged")
        webhook = ""
    context = ssl.create_default_context(cafile=str(SERVICE_ACCOUNT / "ca.crt"))
    kube = build_opener(NoRedirect(), HTTPSHandler(context=context))
    alerts = (
        Alert(SCRAPER, "scraper_no_ready_replicas", 300),
        Alert(STT, "stt_worker_unavailable", 300),
        Alert(STT, "stt_queue_stalled", 900),
    )
    unavailable = set()
    stt_url = f"http://{STT}.{namespace}.svc:8000"
    LOG.info("alert monitor started cluster=%s namespace=%s webhook=%s",
             cluster, namespace, "enabled" if webhook else "disabled")
    first_poll = True
    while True:
        scraper = sample("scraper", lambda: scraper_unready(kube, namespace), unavailable)
        metrics = sample("stt metrics", lambda: read(stt_url + "/metrics").decode(), unavailable)
        worker, backlog, last_finished = None, None, None
        if metrics is not None:
            worker = sample("worker", lambda: worker_unavailable(metrics), unavailable)
            queued = sample("queue size", lambda: metric_value(metrics, "finance_queued_jobs"), unavailable)
            if queued == 0:
                backlog, last_finished = False, None
            elif queued:
                queue = sample("queue activity", lambda: queue_activity(json.loads(read(stt_url + "/jobs"))),
                               unavailable)
                if queue is not None:
                    backlog, last_finished = queue
        if first_poll:
            LOG.info("initial sample scraper_unready=%s worker_unavailable=%s queue_nonempty=%s",
                     scraper, worker, backlog)
            first_poll = False
        now = time.monotonic()
        progress = None if last_finished is None else now - max(0, time.time() - last_finished)

        for alert, condition, activity in zip(alerts, (scraper, worker, backlog), (None, None, progress)):
            previous_since = alert.since
            change = alert.observe(condition, now, activity)
            since = previous_since if change == "resolved" else alert.since
            payload = {
                "service": alert.service, "code": alert.code, "job_id": None,
                "namespace": namespace, "cluster": cluster,
                "duration_seconds": math.floor(now - since) if since is not None else 0,
            }
            if change:
                LOG.info("%s %s", change, json.dumps(payload))
            if webhook and condition is True and alert.firing and not alert.delivered:
                try:
                    notify(webhook, payload)
                except (OSError, ValueError):
                    LOG.warning("webhook delivery failed code=%s", alert.code)
                else:
                    alert.delivered = True
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
