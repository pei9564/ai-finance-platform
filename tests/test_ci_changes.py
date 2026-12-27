import unittest

from scripts.ci_changes import plan


class ChangeRoutingTests(unittest.TestCase):
    def test_services_build_independently(self):
        for folder, image in [("scraper", "ai-finance-platform/scraper"), ("stt-worker", "ai-finance-platform/stt-worker")]:
            self.assertEqual(plan([f"services/{folder}/Dockerfile"]),
                             ([{"service": folder, "image": image}], True))

    def test_cross_service_and_shared_changes(self):
        for paths in [["services/scraper/src/foo.py", "services/stt-worker/app/foo.py"],
                      ["scripts/promote_homelab.py"], ["shared/types.py"], [".github/workflows/build-image.yml"]]:
            self.assertEqual(plan(paths), plan([], full=True))
        self.assertEqual(len(plan([], full=True)[0]), 2)

    def test_non_image_changes(self):
        self.assertEqual(plan(["README.md", "services/scraper/README.md",
                               "k8s/base/stt.yaml", "docker-compose.yml"]), ([], False))
        self.assertEqual(plan(["e2e/serve.py"]), ([], True))
