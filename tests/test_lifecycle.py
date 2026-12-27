import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lifecycle as ops


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.k = Mock()
        self.version = json.dumps({'serverVersion': {'gitVersion': ops.REQ['k3s']},
                                   'clientVersion': {'gitVersion': ops.REQ['kubectl']}})
        self.k.run.return_value = self.version

    def test_cpu_no_gpu_or_flux(self):
        with patch.object(ops, 'local') as local:
            ops.doctor(self.k, 'cpu-agent', 'pre')
            local.assert_not_called()

    def test_pre_without_flux_and_post_missing_crds(self):
        with patch.object(ops, 'local', return_value='flux: ' + ops.FLUX['cli']):
            ops.doctor(self.k, 'server', 'pre')
            self.k.get.side_effect = RuntimeError('CRDs missing')
            with self.assertRaises(RuntimeError):
                ops.doctor(self.k, 'server', 'post')

    def test_version_mismatch(self):
        self.k.run.return_value = self.version.replace(ops.REQ['k3s'], 'v0')
        with self.assertRaises(ops.CheckFailed):
            ops.doctor(self.k, 'server', 'pre')

    def test_install_never_reconfigures_existing_cluster(self):
        self.k.run.return_value = 'namespace/flux-system'
        with patch.object(ops, 'local', return_value='flux: ' + ops.FLUX['cli']), patch.object(ops, 'check') as check:
            ops.install(self.k)
            check.assert_called_once_with(self.k)
            self.assertEqual(self.k.run.call_count, 1)

    def test_denied_stops_install(self):
        self.k.run.side_effect = RuntimeError('denied')
        with patch.object(ops, 'local', return_value='flux: ' + ops.FLUX['cli']), self.assertRaises(RuntimeError):
            ops.install(self.k)
        self.assertEqual(self.k.run.call_count, 1)

    def test_suspended_stays_suspended(self):
        with patch.object(ops, 'check'), patch.object(ops, 'preflight'), patch.object(
                ops, 'lookup', return_value={'spec': {'suspend': True}}), self.assertRaises(ops.CheckFailed):
            ops.enable(self.k)
        self.k.run.assert_not_called()

    def test_dry_run_redacts_pod_template(self):
        self.k.run.side_effect = RuntimeError('private spec.template field is immutable')
        with self.assertRaises(ops.CheckFailed) as ctx:
            ops.dry_run(self.k, {'kind': 'Job', 'metadata': {'name': 'finance-schema'}})
        self.assertIn('Job/finance-schema (immutable)', str(ctx.exception))
        self.assertNotIn('private', str(ctx.exception))

    def test_job_preview_retains_controller_ownership(self):
        for kind, manager in [('Job', 'finance-job-preview'), ('Deployment', 'kustomize-controller')]:
            ops.dry_run(self.k, {'kind': kind, 'metadata': {'name': 'test'}})
            args = self.k.run.call_args.args
            self.assertIn('--field-manager=' + manager, args)
            self.assertIn('--dry-run=server', args)
            self.assertNotIn('--force-conflicts', args)
