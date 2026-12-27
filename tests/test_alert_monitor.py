"""Verify the alert windows without interrupting live services."""

from datetime import datetime, timezone
from pathlib import Path
import runpy

import unittest


MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "k8s/optional/monitor/alerts.py"))
Alert = MODULE["Alert"]
queue_activity = MODULE["queue_activity"]
worker_unavailable = MODULE["worker_unavailable"]

class MonitorTests(unittest.TestCase):


    def test_worker_requires_a_continuous_five_minute_observation(self):
        alert = Alert("stt-ai-worker", "worker_unavailable", 300)
        assert alert.observe(True, 0) is None
        assert alert.observe(True, 299) is None
        assert alert.observe(None, 300) is None
        assert alert.observe(True, 330) is None
        assert alert.observe(True, 630) == "firing"
        assert alert.observe(True, 660) is None
        assert alert.observe(False, 690) == "resolved"


    def test_queue_progress_resets_window_without_adding_a_second_wait(self):
        alert = Alert("stt-ai-worker", "queue_stalled", 900)
        assert alert.observe(True, 0) is None
        assert alert.observe(True, 720, progress=700) is None
        assert alert.observe(True, 1599, progress=700) is None
        assert alert.observe(True, 1600, progress=700) == "firing"
        assert alert.observe(True, 1630, progress=1620) == "resolved"
        assert alert.observe(False, 1660) is None
        assert alert.observe(True, 1690, progress=1620) is None
        assert alert.observe(True, 2590, progress=1620) == "firing"


    def test_queue_uses_successful_finished_at_only(self):
        completed = datetime(2026, 11, 25, tzinfo=timezone.utc)
        payload = {"queue_size": 2, "jobs": [
            {"status": "done", "finished_at": completed.isoformat()},
            {"status": "error", "finished_at": "2026-11-26T00:00:00Z"},
            {"status": "running", "finished_at": None},
        ]}
        assert queue_activity(payload) == (True, completed.timestamp())
        assert queue_activity({**payload, "queue_size": 0}) == (False, None)


    def test_missing_health_metric_is_unknown_not_worker_failure(self):
        assert worker_unavailable('finance_worker_up{service="stt"} 0.0\n')
        assert not worker_unavailable('finance_worker_up{service="stt"} 1.0\n')
        with self.assertRaisesRegex(ValueError, "metric missing"):
            worker_unavailable('finance_queued_jobs{service="stt"} 5.0\n')

    def test_optional_resources_are_isolated(self):
        import subprocess
        import yaml
        for path in ("tests/fixtures/legacy-headlamp", "k8s/optional/monitor"):
            resources = list(yaml.safe_load_all(subprocess.check_output(
                ["kubectl", "kustomize", path])))
            for obj in resources:
                self.assertEqual(obj["metadata"]["namespace"], "finance")
                self.assertNotIn(obj["metadata"]["name"], ("finance-scraper-service", "stt-ai-worker"))
                self.assertFalse(obj["kind"].startswith("Cluster"))
                if obj["kind"] == "Role":
                    for rule in obj["rules"]:
                        self.assertLessEqual(set(rule["verbs"]), {"get", "list", "watch"})
                        self.assertFalse({"*", "secrets", "pods/log"} & set(rule["resources"]))
            if path.endswith("legacy-headlamp"):
                self.assertTrue(any("deployments" in r["resources"] and "list" in r["verbs"]
                                    for obj in resources for r in obj.get("rules", [])))
