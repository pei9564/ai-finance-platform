import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import helm_infra as h


class HelmTests(unittest.TestCase):
    def test_explicit_pins(self):
        for key in h.ADDONS:
            repo, release = yaml.safe_load_all((h.BASE / key / 'release.yaml').read_text())
            spec = release['spec']['chart']['spec']
            self.assertRegex(spec['version'], r'^\d+\.\d+\.\d+$')
            self.assertEqual(spec['sourceRef']['name'], repo['metadata']['name'])
            self.assertEqual(release['metadata']['name'], 'infra-' + key)
            if key == 'gpu':
                self.assertEqual('v' + spec['version'], h.REQ['gpu']['device_plugin'])
            if key == 'headlamp':
                self.assertFalse(release['spec']['values']['clusterRoleBinding']['create'])
                self.assertFalse(release['spec']['values']['config']['unsafeUseServiceAccountToken'])

    def test_legacy_dashboard_guard(self):
        for old in [{'spec': {'replicas': 1}}, {'spec': {'replicas': 0}, 'status': {'replicas': 1}}]:
            k = Mock()
            k.run.return_value = json.dumps(old)
            with self.assertRaises(h.CheckFailed):
                h.guard(k, 'headlamp')

    def test_gpu_guard_all_namespaces(self):
        k = Mock()
        pod = {'containers': [{'image': 'nvcr.io/nvidia/k8s-device-plugin:v0.17.0'}]}
        k.run.side_effect = ['node/test', json.dumps({'items': [{'spec': {'template': {'spec': pod}}}]})]
        with self.assertRaisesRegex(h.CheckFailed, 'Existing NVIDIA'):
            h.guard(k, 'gpu')

    def test_existing_monitoring_or_suspended_owner(self):
        k = Mock()
        k.run.return_value = 'crd/prometheuses.monitoring.coreos.com'
        with self.assertRaises(h.CheckFailed):
            h.guard(k, 'monitoring')
        k.run.return_value = '{"spec":{"suspend":true}}'
        with self.assertRaises(h.CheckFailed):
            h.create_missing(k, [{'kind': 'Kustomization', 'metadata': {'name': 'test'}, 'spec': {}}])

    def test_second_install_uses_named_resource_and_does_not_write(self):
        k = Mock()
        obj = {'kind': 'Deployment', 'metadata': {'name': 'helm-controller'},
               'spec': {'template': {'spec': {'containers': [{'image': h.IMAGE}]}}}}
        k.run.return_value = json.dumps(obj)
        h.create_missing(k, [obj])
        k.run.assert_called_once_with('get', 'deployment', 'helm-controller', '-n',
                                      'flux-system', '--ignore-not-found', '-o', 'json')
