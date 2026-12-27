import unittest

from scripts.ci.promote_homelab import deployments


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

    def test_release_preserves_runtime(self):
        from scripts.ci.promote_homelab import release_resources
        state = {name: {"digest": "sha256:" + "a" * 64}
                 for name in ("scraper", "stt-worker")}
        items = release_resources(state)
        self.assertEqual(sorted(x["kind"] for x in items),
                         ["ConfigMap", "ConfigMap", "Deployment", "Deployment"])
        configs = {x["metadata"]["name"]: x["data"] for x in items if x["kind"] == "ConfigMap"}
        for d in items:
            if d["kind"] != "Deployment":
                continue
            pod = d["spec"]["template"]["spec"]
            self.assertNotIn("finance.node/role", pod.get("nodeSelector", {}))
            c = pod["containers"][0]
            config = configs[c["envFrom"][0]["configMapRef"]["name"]]
            service = "stt-worker" if c["name"] == "stt" else "scraper"
            self.assertTrue(c["image"].endswith(service + "@" + state[service]["digest"]))
            env = [e["name"] for e in c["env"]]
            url = "DB_URL" if service == "stt-worker" else "PG_DSN"
            for key in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
                self.assertLess(env.index(key), env.index(url))
            self.assertEqual(c["readinessProbe"]["httpGet"]["path"], "/readyz")
            self.assertTrue(pod["imagePullSecrets"])
            if service == "stt-worker":
                self.assertEqual(config["DEVICE"], "cuda")
                self.assertEqual(pod["runtimeClassName"], "nvidia")
                self.assertEqual(c["resources"]["limits"]["nvidia.com/gpu"], 1)
                self.assertEqual({v["name"] for v in c["volumeMounts"]}, {"uploads", "hf-cache"})

    def test_migration_is_separate_and_required(self):
        from pathlib import Path
        import yaml
        from scripts.ci.promote_homelab import migration_files, release_resources

        state = {name: {"digest": "sha256:" + "a" * 64, "source": "b" * 40}
                 for name in ("database", "scraper", "stt-worker")}
        self.assertNotIn("Job", [r["kind"] for r in release_resources(state)])
        files = migration_files(state)
        self.assertEqual(files["migration/kustomization.yaml"]["resources"], ["job.json"])
        job = files["migration/job.json"]
        self.assertEqual(job["metadata"]["name"], "finance-schema-" + "b" * 16)
        pod = job["spec"]["template"]["spec"]
        self.assertFalse(pod["automountServiceAccountToken"])
        c = pod["containers"][0]
        self.assertTrue(c["image"].endswith("/database@" + state["database"]["digest"]))
        env = {e["name"]: e for e in c["env"]}
        for name in ("PGUSER", "PGDATABASE", "PGPASSWORD"):
            self.assertEqual(env[name]["valueFrom"]["secretKeyRef"]["name"], "app-secrets")
        _, apps, schema = yaml.safe_load_all(Path("k8s/gitops/homelab.yaml").read_text())
        self.assertEqual(apps["spec"]["dependsOn"], [{"name": schema["metadata"]["name"]}])
        self.assertEqual(schema["spec"]["sourceRef"], apps["spec"]["sourceRef"])
        self.assertEqual(schema["spec"]["path"], "./migration")
        self.assertTrue(schema["spec"]["wait"])
        state["database"]["digest"] = "latest"
        with self.assertRaises(ValueError):
            migration_files(state)


class PromotionRemoteTests(unittest.TestCase):
    def setUp(self):
        import os
        import tempfile
        from pathlib import Path
        from scripts.ci.promote_homelab import git
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        self.git = git
        git("init", "-q", "--bare", "remote")
        git("init", "-q", "-b", "main", "work")
        os.chdir("work")
        git("remote", "add", "origin", "../remote")
        git("config", "user.name", "tester")
        git("config", "user.email", "test@example.org")
        self.files = Path("artifacts")
        Path("database/migrations").mkdir(parents=True)
        Path("database/migrations/test.sql").touch()
        git("add", "database")
        self.first = self.advance()
        self.publish("a", "scraper", "stt-worker")
        self.initial = self.tip()

    def advance(self):
        self.git("commit", "-q", "--allow-empty", "-m", "build")
        self.git("push", "-q", "origin", "main")
        return self.git("rev-parse", "HEAD")

    def tip(self):
        return self.git("ls-remote", "origin", "refs/heads/deploy/homelab").split()[0]

    def state(self):
        import json
        return json.loads(self.git("show", self.tip() + ":release.json"))

    def publish(self, digit, *services):
        from scripts.ci.promote_homelab import promote
        expected = []
        for service in (*services, "database"):
            folder = self.files / ("digest-" + service)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "digest.txt").write_text("sha256:" + digit * 64)
            expected.append({"service": service})
        promote(self.files, expected)

    def test_atomic_retry_stale_and_invalid(self):
        from scripts.ci.promote_homelab import promote
        self.advance()
        self.publish("b", "scraper")
        self.assertEqual(self.state()["stt-worker"]["source"], self.first)
        before = self.tip()
        latest = self.advance()
        with self.assertRaises(ValueError):
            self.publish("z", "scraper")
        (self.files / "digest-stt-worker/digest.txt").unlink()
        with self.assertRaises(FileNotFoundError):
            promote(self.files, [{"service": "stt-worker"}])
        self.assertEqual(before, self.tip())
        self.publish("c", "scraper", "stt-worker")
        final = self.tip()
        self.assertEqual(self.git("rev-parse", final + "^"), before)
        self.assertTrue(all(v["source"] == latest for v in self.state().values()))
        self.publish("c", "scraper", "stt-worker")
        self.git("checkout", "-q", self.first)
        self.publish("a", "scraper", "stt-worker")
        self.assertEqual(final, self.tip())

    def test_real_non_fast_forward_retry(self):
        from unittest.mock import patch
        import subprocess
        other = self.advance()
        self.publish("b", "stt-worker")
        competing = self.tip()
        # Rewind only the disposable bare fixture before simulating another writer.
        self.git("--git-dir=../remote", "update-ref", "refs/heads/deploy/homelab", self.initial)
        latest = self.advance()
        run = subprocess.run
        attempts = []

        def race(cmd, **kwargs):
            if cmd[:2] == ["git", "push"]:
                if not attempts:
                    run(["git", "push", "origin", competing + ":refs/heads/deploy/homelab"], check=True)
                attempts.append(1)
            return run(cmd, **kwargs)

        with patch("subprocess.run", race):
            self.publish("c", "scraper")
        self.assertEqual(len(attempts), 2)
        self.assertEqual(self.state()["stt-worker"]["source"], other)
        self.assertEqual(self.state()["scraper"]["source"], latest)

    def test_rollback_preview_apply_and_recovery(self):
        from unittest.mock import patch
        from scripts.ci import rollback_homelab as rb
        self.advance()
        self.publish("b", "scraper", "stt-worker")
        head = self.tip()
        with patch.object(rb, "BASELINE", self.first):
            for target in ("HEAD", self.first):
                with self.assertRaises(ValueError):
                    rb.rollback(target, head, True)
            with self.assertRaises(ValueError):
                rb.rollback(self.initial, self.initial, True)
            rb.rollback(self.initial, head)
            self.assertEqual(self.tip(), head)
            result = rb.rollback(self.initial, head, True)
            self.assertEqual(self.tip(), result)
            self.assertEqual(self.git("rev-parse", result + "^"), head)
            self.assertEqual(self.git("diff", "--name-only", head, result, "--", "migration"), "")
            self.assertEqual(self.state()["scraper"]["source"], self.first)
            self.assertEqual(self.state()["stt-worker"]["source"], self.first)
            with self.assertRaises(ValueError):
                rb.rollback(self.initial, head, True)
            newest = self.advance()
            self.publish("c", "scraper", "stt-worker")
            self.assertTrue(all(v["source"] == newest for v in self.state().values()))
