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

    def test_release_preserves_runtime(self):
        from scripts.promote_homelab import release_resources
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
        from scripts.promote_homelab import migration_files, release_resources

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
