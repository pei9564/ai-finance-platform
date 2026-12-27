"""Opt in to Flux Helm support and independent infrastructure reconcilers."""
import argparse
import json
import subprocess
import sys

import yaml

from scripts.k8s.flux import (CheckFailed, FLUX, NS, REQ, ROOT, Kubectl, add_cluster_args,
                       check, expect, local, lookup)

BASE = ROOT / 'k8s/helm'
CRD = 'helmreleases.helm.toolkit.fluxcd.io'
KS = 'kustomizations.kustomize.toolkit.fluxcd.io'
CONTROLLER = 'helm-controller'
IMAGE = 'ghcr.io/fluxcd/helm-controller:' + REQ['helm_controller']
ADDONS = ('headlamp', 'monitoring', 'gpu')


def controller_objects():
    expect('Flux CLI', local('flux', 'version', '--client').split()[-1], FLUX['cli'])
    manifest = local('flux', 'install', '--export', '--version=' + FLUX['cli'],
                     '--components=' + ','.join([*FLUX['controllers'], CONTROLLER]),
                     '--namespace=' + NS)
    allowed = {('CustomResourceDefinition', CRD), ('ServiceAccount', CONTROLLER),
               ('Deployment', CONTROLLER)}
    objects = {(o['kind'], o['metadata']['name']): o for o in yaml.safe_load_all(manifest)}
    if not allowed <= objects.keys():
        raise CheckFailed('Incomplete Flux export')
    dep = objects['Deployment', CONTROLLER]
    expect(CONTROLLER, dep['spec']['template']['spec']['containers'][0]['image'], IMAGE)
    return [objects['CustomResourceDefinition', CRD], objects['ServiceAccount', CONTROLLER], dep]


def create_missing(k, objects):
    pending = []
    for obj in objects:
        body = json.dumps(obj)
        resource = {'CustomResourceDefinition': 'crd', 'ServiceAccount': 'serviceaccount',
                    'Deployment': 'deployment', 'Kustomization': KS,
                    'GitRepository': 'gitrepositories.source.toolkit.fluxcd.io'}[obj['kind']]
        actual = lookup(k, resource, obj['metadata']['name'])
        if actual is not None:
            spec = actual.get('spec', {})
            if obj['kind'] in ('GitRepository', 'Kustomization'):
                if spec.get('suspend') or any(spec.get(key) != value for key, value in obj['spec'].items()
                                              if key not in ('interval', 'timeout')):
                    raise CheckFailed('Existing GitOps object differs or is suspended. Inspect manually.')
            if obj['kind'] == 'Deployment':
                expect(CONTROLLER, spec['template']['spec']['containers'][0]['image'], IMAGE)
            continue
        k.run('create', '--dry-run=server', '-f', '-', input=body)
        pending.append(body)
    for body in pending:
        print(k.run('create', '-f', '-', input=body).strip())


def controller(k, install):
    check(k)
    if install:
        for name in ('cluster-reconciler-' + NS, 'crd-controller-' + NS):
            binding = k.get('clusterrolebinding', name, False)
            if not any(s.get('kind') == 'ServiceAccount' and s.get('name') == CONTROLLER
                       and s.get('namespace') == NS for s in binding.get('subjects', [])):
                raise CheckFailed('Review Flux RBAC before installing Helm. Missing subject in ' + name)
        create_missing(k, controller_objects())
    for crd in (CRD, 'helmrepositories.source.toolkit.fluxcd.io', 'helmcharts.source.toolkit.fluxcd.io'):
        k.run('wait', '--for=condition=Established', 'crd/' + crd, '--timeout=15s')
    subprocess.run([*k.command, '-n', NS, 'rollout', 'status', 'deployment/' + CONTROLLER,
                    '--timeout=180s'], env=k.env, check=True)
    dep = lookup(k, 'deployment', CONTROLLER)
    expect(CONTROLLER, dep['spec']['template']['spec']['containers'][0]['image'], IMAGE)


def guard(k, addon):
    if addon == 'headlamp':
        old = lookup(k, 'deployment', 'finance-headlamp', 'finance')
        if old and (old['spec'].get('replicas', 1) or old.get('status', {}).get('replicas', 0)):
            raise CheckFailed('Legacy dashboard still active. See k8s/helm/README.md for cutover.')
        k.get('namespace', 'finance', False)
    elif addon == 'gpu':
        k.get('runtimeclass', 'nvidia', False)
        if not k.run('get', 'nodes', '-l', 'finance.node/role=gpu', '-o', 'name').strip():
            raise CheckFailed('Missing finance.node/role=gpu node')
        for ds in json.loads(k.run('get', 'daemonsets', '-A', '-o', 'json'))['items']:
            if any('nvidia/k8s-device-plugin' in c['image'] for c in ds['spec']['template']['spec']['containers']):
                raise CheckFailed('Existing NVIDIA plugin. Schedule a separate GPU maintenance window.')
    else:
        if k.run('get', 'crd', 'prometheuses.monitoring.coreos.com', '--ignore-not-found', '-o', 'name').strip():
            raise CheckFailed('Existing monitoring CRDs. Review ownership before installing.')


def enable(k, addon):
    name = 'infra-' + addon
    owner = lookup(k, KS, name)
    if not owner:
        if lookup(k, CRD, name):
            raise CheckFailed('Unmanaged HelmRelease already exists')
        guard(k, addon)
    source = yaml.safe_load((BASE / 'source.yaml').read_text())
    spec = dict(interval='5m', path='./k8s/helm/' + addon, prune=False, wait=True,
                timeout='15m', sourceRef=dict(kind='GitRepository', name=source['metadata']['name']))
    obj = dict(apiVersion='kustomize.toolkit.fluxcd.io/v1', kind='Kustomization',
               metadata=dict(namespace=NS, name=name), spec=spec)
    create_missing(k, [source, obj])
    subprocess.run([*k.command, '-n', NS, 'wait', '--for=condition=Ready', KS + '/' + name,
                    '--timeout=15m'], env=k.env, check=True)
    print(k.run('-n', NS, 'get', CRD, name))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    add_cluster_args(parser)
    parser.add_argument('action', choices=['install', 'check', *ADDONS])
    args = parser.parse_args()
    kube = Kubectl(args)
    try:
        controller(kube, args.action == 'install')
        if args.action in ADDONS:
            enable(kube, args.action)
    except CheckFailed as exc:
        sys.exit(str(exc))
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError, ValueError) as exc:
        sys.exit(f'Helm infrastructure check failed ({type(exc).__name__}). Check context, RBAC and flux-system events.')
