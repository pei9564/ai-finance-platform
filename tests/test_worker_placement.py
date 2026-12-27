import unittest

from scripts.ci.promote_homelab import release_resources
from scripts.k8s.placement import WORKER_PATCHES, render_placement


class PlacementTests(unittest.TestCase):
    def test_only_scraper_changes(self):
        objects = release_resources({name: {"digest": "sha256:" + "1" * 64}
                                     for name in ("scraper", "stt-worker")})
        self.assertEqual(render_placement(objects, []), objects)
        actual = render_placement(objects, WORKER_PATCHES)
        expected = {obj["metadata"]["name"]: obj for obj in objects}
        spec = expected["finance-scraper-service"]["spec"]
        spec["strategy"] = {"type": "RollingUpdate", "rollingUpdate": {"maxSurge": 0, "maxUnavailable": 1}}
        spec["template"]["spec"].update(
            nodeSelector={"finance.node/role": "worker"},
            tolerations=[{"key": "finance.node/dedicated", "operator": "Equal",
                          "value": "worker", "effect": "NoSchedule"}],
        )
        self.assertEqual({obj["metadata"]["name"]: obj for obj in actual}, expected)

    def test_unreviewed_patches_block_preview(self):
        with self.assertRaises(ValueError):
            render_placement([], [{"patch": "unknown"}])
