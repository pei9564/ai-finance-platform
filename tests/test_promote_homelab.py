import unittest

from scripts.promote_homelab import deployments


class DeploymentTests(unittest.TestCase):
    def test_preserve_immutable_selectors_and_pod_labels(self):
        state = {name: {"digest": "sha256:" + "a" * 64}
                 for name in ("scraper", "stt-worker")}
        specs = {d["metadata"]["name"]: d["spec"] for d in deployments(state)}
        for name, app in (("finance-scraper-service", "scraper"), ("stt-ai-worker", "stt")):
            with self.subTest(name=name):
                spec = specs[name]
                self.assertEqual(spec["selector"], {"matchLabels": {"app": app}})
                self.assertEqual(spec["template"]["metadata"]["labels"], {"app": app})
