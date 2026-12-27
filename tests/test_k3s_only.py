import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class DeploymentEntryPoints(unittest.TestCase):
    def test_retired_targets(self):
        for target in ("up", "down", "auto-update", "restore", "config", "restart"):
            with self.subTest(target=target):
                result = subprocess.run(["make", "-n", target], capture_output=True)
                self.assertNotEqual(result.returncode, 0)

    def test_flux_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            cli = Path(folder) / "kubectl"
            cli.write_text("""#!/bin/sh
if [ "$1" = "-n" ]; then shift 2; fi
case "$1" in
    config) exit 0 ;;
    api-resources) echo kustomizations.kustomize.toolkit.fluxcd.io ;;
    get) case "$OWNER" in
        flux) echo finance-homelab ;;
        denied) exit 1 ;;
    esac ;;
    apply) echo APPLIED ;;
    *) exit 2 ;;
esac
""")
            cli.chmod(0o700)
            for owner in ("flux", "denied", "absent"):
                with self.subTest(owner=owner):
                    result = subprocess.run(
                        ["make", "k8s-deploy", f"KUBECTL={cli}", "KUBE_CONTEXT="],
                        env={**os.environ, "OWNER": owner}, capture_output=True, text=True)
                    self.assertEqual(result.returncode == 0, owner == "absent", result.stderr)
                    self.assertEqual("APPLIED" in result.stdout, owner == "absent", result.stderr)
