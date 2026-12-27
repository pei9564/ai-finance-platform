import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import smoke_test_stt as smoke
from verify_deployment import CheckFailed, flux_revision


class SmokeTests(unittest.TestCase):
    def test_audio(self):
        with wave.open(str(smoke.ROOT / "scripts/fixtures/market.wav")) as audio:
            self.assertEqual(audio.getnchannels(), 1)
            self.assertTrue(14 < audio.getnframes() / audio.getframerate() < 19)

    def test_worker_activity_only(self):
        rows = ["0 123 C 15 10", "0 234 C 99 11", "0 123 G 90 10", "0 123 C - -"]
        self.assertEqual(smoke.peak_sm(rows, {"123"}), 15)
        self.assertEqual(smoke.peak_sm(rows, {"345"}), 0)

    def test_keywords_and_ui(self):
        text = "Financial report. The stock market opened."
        digest = hashlib.sha256(text.encode()).hexdigest()
        self.assertEqual(smoke.validate_text(text, digest), 4)
        with self.assertRaises(CheckFailed):
            smoke.validate_text(text, "0"*64)
        with self.assertRaises(CheckFailed):
            smoke.validate_text("stock", hashlib.sha256(b"stock").hexdigest())

    def test_cleanup_identity(self):
        topic = "smoke-" + "a"*32
        job = dict(id="a"*12, type="file", topic=topic)
        self.assertTrue(smoke.owned(job, job["id"], topic))
        self.assertFalse(smoke.owned(job, job["id"], "smoke-" + "b"*32))
        self.assertFalse(smoke.owned(job, "c"*12, topic))
        self.assertFalse(smoke.owned(dict(job, type="url"), job["id"], topic))

    def test_refuse_busy_worker(self):
        with patch.object(smoke, "request", side_effect=['{"device":"cuda","queue_size":0}', '{"total":1}']):
            with self.assertRaisesRegex(CheckFailed, "busy"):
                smoke.smoke(None, "", {}, 30)

    def test_migration_revision_mismatch(self):
        k = Mock()
        status = {"conditions": [{"type":"Ready","status":"True"}]}
        rev = "deploy/homelab@sha1:" + "a"*40
        k.run.side_effect = [
            json.dumps({"spec":{}, "status":dict(status, artifact={"revision":rev})}),
            json.dumps({"spec":{}, "status":dict(status, lastAppliedRevision="stale")}),
        ]
        with self.assertRaisesRegex(CheckFailed, "revision mismatch"):
            flux_revision(k)

    def test_capacity_and_foreign_gpu_work(self):
        from test_capacity import check_memory
        with self.assertRaisesRegex(SystemExit, "Insufficient"):
            check_memory("MemAvailable: 2048000 kB", 4096)
        check_memory("MemAvailable: 8388608 kB", 4096)
        with patch.object(smoke.subprocess, 'check_output', return_value='101\n102'), patch.object(
                smoke.Path, 'read_text', side_effect=['pod-uid', 'other']):
            with self.assertRaisesRegex(CheckFailed, 'another CUDA'):
                smoke.gpu_pids('pod-uid')

    def test_flux_error_identifies_resource_without_message(self):
        k = Mock()
        k.run.return_value = json.dumps({"spec": {}, "status": {"conditions": [
            {"type": "Ready", "status": "False", "reason": "GitOperationFailed", "message": "private"}]}})
        with self.assertRaisesRegex(CheckFailed, 'gitrepositories/finance-homelab.*GitOperationFailed') as ctx:
            flux_revision(k)
        self.assertNotIn('private', str(ctx.exception))
