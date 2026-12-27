import unittest

from scripts.ci.changes import plan


class ChangeRoutingTests(unittest.TestCase):
    def test_services_build_independently(self):
        for folder, image in [("scraper", "ai-finance-platform/scraper"), ("stt-worker", "ai-finance-platform/stt-worker")]:
            self.assertEqual(plan([f"services/{folder}/Dockerfile"]),
                             ([{"service": folder, "image": image}, {"service": "database", "image": "ai-finance-platform/database"}], True))

    def test_cross_service_and_shared_changes(self):
        for paths in [["services/scraper/src/foo.py", "services/stt-worker/app/foo.py"],
                      ["shared/types.py"], [".github/workflows/build-image.yml"]]:
            self.assertEqual(plan(paths), plan([], full=True))
        self.assertEqual(len(plan([], full=True)[0]), 3)

    def test_release_tooling_does_not_redeploy_apps(self):
        paths = [".github/workflows/ci.yml", "scripts/ci/changes.py",
                 "scripts/ci/promote_homelab.py", "k8s/requirements.yaml"]
        self.assertEqual(plan(paths), ([], False))
        service = ["services/scraper/src/foo.py"]
        self.assertEqual(plan(paths + service), plan(service))

    def test_readme_sweep_does_not_publish(self):
        docs = ["README.md", "shared/README.md", "services/scraper/README.md",
                "database/README.md", "e2e/README.md", "k8s/helm/README.md"]
        self.assertEqual(plan(docs), ([], False))
        self.assertEqual(plan(docs + ["shared/pyproject.toml"]), plan([], full=True))

    def test_database_only(self):
        self.assertEqual(plan(["database/migrations/env.py"]),
                         ([{"service": "database", "image": "ai-finance-platform/database"}], True))

    def test_non_image_changes(self):
        self.assertEqual(plan(["README.md", "services/scraper/README.md",
                               "k8s/base/stt.yaml", "Makefile"]), ([], False))
        self.assertEqual(plan(["e2e/serve.py"]), ([], True))
