import subprocess
import tempfile
import unittest
from pathlib import Path


class InitTests(unittest.TestCase):
    def test_create_only_missing_and_stop_on_error(self):
        with tempfile.TemporaryDirectory() as directory:
            mock = Path(directory) / "kubectl"
            mock.write_text("""#!/bin/sh
case "$1:$2" in
    get:-f)
        if test -f "$0.fail"; then exit 1; fi
        if test -f "$0.$(basename "$3")"; then echo existing; fi ;;
    create:-f)
        test -f "$3" || exit 1
        echo "created $(basename "$3")"
        touch "$0.$(basename "$3")" ;;
esac
""")
            mock.chmod(0o700)
            cmd = ["make", "k8s-init", f"KUBECTL={mock}", "KUBE_CONTEXT="]
            first = subprocess.check_output(cmd, text=True)
            self.assertIn("created namespace.yaml", first)
            self.assertIn("created stt-uploads.yaml", first)
            self.assertNotIn("created", subprocess.check_output(cmd, text=True))
            Path(str(mock) + ".fail").touch()
            failure = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(failure.returncode, 0)
            self.assertNotIn("created", failure.stdout)
