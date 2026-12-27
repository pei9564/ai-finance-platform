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
        import shutil
        import sys
        with tempfile.TemporaryDirectory() as folder:
            cli = Path(folder) / "kubectl"
            for name in ("printf", "dirname", "date", "cat", "make"):
                (cli.parent / name).symlink_to(shutil.which(name))
            cli.write_text("""#!/bin/sh
test "$KUBECONFIG" = /test && test "$2" = test || exit 4
shift 2
if [ "$1" = "--request-timeout=20s" ]; then shift; fi
case "$1" in
    config) exit 0 ;;
    get)
        case "$OWNER" in
            denied) exit 1 ;;
            absent) exit 0 ;;
        esac
        case "$3" in
            kustomizations.*) echo crd ;;
            finance-homelab) if [ "$OWNER" = flux ]; then echo owner; fi ;;
            finance-schema) if [ "$OWNER" = suspended ]; then echo suspended; fi ;;
        esac ;;
    kustomize) cat "$FIXTURE" ;;
    apply) echo FORBIDDEN; exit 5 ;;
    create) cat ;;
    *) exit 2 ;;
esac
""")
            cli.chmod(0o700)
            fixture = cli.parent / "base"
            fixture.write_bytes(subprocess.check_output(["kubectl", "kustomize", "k8s/base"]))
            for owner in ("flux", "denied", "absent", "suspended", "unmanaged"):
                for overlay in ("cpu", "homelab"):
                    with self.subTest(owner=owner, overlay=overlay):
                        result = subprocess.run(
                            ["make", "k8s-deploy", f"PYTHON={sys.executable}", "KUBE_CONTEXT=test",
                             "KUBE_CONFIG=/test", f"K8S_OVERLAY={overlay}"],
                            env={**os.environ, "PATH": folder, "OWNER": owner, "FIXTURE": str(fixture)},
                            capture_output=True, text=True)
                        allowed = owner in ("absent", "unmanaged")
                        self.assertEqual(result.returncode == 0, allowed, result.stderr)
                        self.assertEqual("StatefulSet" in result.stdout, allowed)
                        self.assertNotIn("FORBIDDEN", result.stdout)
                        self.assertNotIn("ghcr.io/", result.stdout)
