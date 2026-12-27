"""Cluster-wide Flux setup, separate from the finance workload opt-in."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import yaml

from scripts.common.kubectl import add_cluster_args, Kubectl
from scripts.k8s.placement import render_placement
from scripts.ci.promote_homelab import release_resources, migration_files, TARGETS
from scripts.validation.verify_deployment import git, verify, flux_revision, CheckFailed

ROOT = Path(__file__).resolve().parents[2]
REQ = yaml.safe_load((ROOT / 'k8s/requirements.yaml').read_text())
FLUX = REQ['flux']
NS = FLUX['namespace']
CRDS = ('gitrepositories.source.toolkit.fluxcd.io', 'kustomizations.kustomize.toolkit.fluxcd.io')


def expect(label, actual, expected):
    print(f'{label} expected={expected} actual={actual}')
    if actual != expected:
        raise CheckFailed(f'{label} mismatch. Review k8s/gitops/README.md before upgrading.')


def local(*args):
    try:
        return subprocess.check_output(args, text=True, timeout=90, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        raise CheckFailed(f'Install or check permissions for {args[0]}') from None


def lookup(k, kind, name, ns=NS):
    result = k.run('get', kind, name, '-n', ns, '--ignore-not-found', '-o', 'json')
    return json.loads(result) if result.strip() else None


def check(k):
    for crd in CRDS:
        obj = k.get('crd', crd, False)
        if not any(c['type'] == 'Established' and c['status'] == 'True' for c in obj['status']['conditions']):
            raise CheckFailed(f'CRD {crd} not established')
        for verb in ('get', 'create', 'patch'):
            expect(f'{verb} {crd}', k.run('auth', 'can-i', verb, crd, '-n', NS).strip(), 'yes')
    for name, version in FLUX['controllers'].items():
        obj = lookup(k, 'deployment', name)
        if not obj:
            raise CheckFailed(f'{name} missing. Run make flux-install on a fresh cluster.')
        image = obj['spec']['template']['spec']['containers'][0]['image']
        expect(name, image.split('@')[0], f'ghcr.io/fluxcd/{name}:{version}')
        status = obj.get('status', {})
        if (status.get('observedGeneration') != obj['metadata']['generation']
                or status.get('availableReplicas', 0) < 1 or not status.get('updatedReplicas')):
            raise CheckFailed(f'{name} rollout incomplete. Inspect pods in {NS}.')


def install(k):
    expect('flux CLI', local('flux', 'version', '--client').split()[-1], FLUX['cli'])
    if k.run('get', 'namespace', NS, '--ignore-not-found', '-o', 'name').strip():
        print('Existing namespace. Preserving controller settings.')
        return check(k)
    for crd in CRDS:
        if k.run('get', 'crd', crd, '--ignore-not-found', '-o', 'name').strip():
            raise CheckFailed('Existing CRDs detected. Inspect the cluster-wide installation.')
    manifest = local('flux', 'install', '--export', '--version=' + FLUX['cli'],
                     '--components=' + ','.join(FLUX['controllers']), '--namespace=' + NS)
    for name, version in FLUX['controllers'].items():
        if f'image: ghcr.io/fluxcd/{name}:{version}' not in manifest:
            raise CheckFailed('Unexpected controller manifest')
    k.run('apply', '--server-side', '-f', '-', input=manifest, timeout=180)
    for name in FLUX['controllers']:
        subprocess.run([*k.command, '-n', NS, 'rollout', 'status', 'deployment/' + name,
                        '--timeout=240s'], env=k.env, check=True)
    check(k)


def dry_run(k, obj):
    label = obj['kind'] + '/' + obj['metadata']['name']
    # The Job controller generates immutable selectors and pod labels on
    # creation. Reusing the creator's field manager can prune them on reapply.
    manager = 'finance-job-preview' if obj['kind'] == 'Job' else 'kustomize-controller'
    try:
        k.run('apply', '--server-side', '--field-manager=' + manager,
              '--dry-run=server', '-f', '-', input=json.dumps(obj))
    except RuntimeError as exc:
        # API errors may contain the entire pod template. Report a category only.
        message = str(exc).lower()
        category = next((reason for reason in ('immutable', 'conflict', 'forbidden',
                        'unauthorized', 'not found', 'invalid', 'timeout')
                        if reason in message), 'API error')
        raise CheckFailed(f'Server dry run failed for {label} ({category})') from None


def preflight(k):
    # Require a reviewed local template match, including every non-image field.
    git('fetch', '-q', 'origin', 'refs/heads/deploy/homelab')
    sha = git('rev-parse', 'FETCH_HEAD')
    state = json.loads(git('show', sha + ':release.json'))
    if set(state) != {*TARGETS, 'database'}:
        raise CheckFailed('Incomplete release')
    # The renderer invokes local kubectl kustomize. Never read a cluster
    # credential for this offline step. The adapter retains the chosen context.
    previous_config = os.environ.get('KUBECONFIG')
    try:
        os.environ['KUBECONFIG'] = os.devnull
        objects = release_resources(state)
    finally:
        if previous_config is None:
            os.environ.pop('KUBECONFIG', None)
        else:
            os.environ['KUBECONFIG'] = previous_config
    expected = migration_files(state)
    expected.update({obj['metadata']['name'] + '.json': obj for obj in objects})
    expected['kustomization.yaml'] = dict(apiVersion='kustomize.config.k8s.io/v1beta1',
                                         kind='Kustomization', resources=[o['metadata']['name'] + '.json' for o in objects])
    for path, obj in expected.items():
        if obj != json.loads(git('show', sha + ':' + path)):
            raise CheckFailed(f'Review template drift in {path} at {sha}')
    apps = lookup(k, CRDS[1], "finance-homelab") or {}
    objects = render_placement(objects, apps.get("spec", {}).get("patches"))
    for obj in [expected['migration/job.json'], *objects]:
        name = obj['metadata']['name']
        if obj['kind'] == 'Deployment':
            live = lookup(k, 'deployment', name, 'finance')
            container = obj['spec']['template']['spec']['containers'][0]
            previous = 'new'
            if live:
                spec = live['spec']
                containers = spec['template']['spec']['containers']
                if (len(containers) != 1 or containers[0]['name'] != container['name']
                        or spec['selector'] != obj['spec']['selector']
                        or (name == 'stt-ai-worker' and spec['strategy']['type'] != 'Recreate')):
                    raise CheckFailed(f'Unexpected selector, containers or strategy for {name}')
                previous = containers[0]['image']
            print(name, previous, '->', container['image'])
        dry_run(k, obj)
    return sha


def enable(k, preview=False):
    check(k)
    sha = preflight(k)
    source, apps, schema = yaml.safe_load_all((ROOT / 'k8s/gitops/homelab.yaml').read_text())
    missing = []
    for obj in (source, schema, apps):
        resource = CRDS[0 if obj is source else 1]
        live = lookup(k, resource, obj['metadata']['name'])
        if live:
            if live['spec'].get('suspend') or any(live['spec'].get(key) != val
                                                   for key, val in obj['spec'].items() if key not in ('interval','retryInterval','timeout')):
                raise CheckFailed('Existing Flux object suspended or differs. Inspect before enabling.')
        else:
            k.run('create', '--dry-run=server', '-f', '-', input=json.dumps(obj))
            missing.append(obj)
    print('Reviewed revision', sha)
    if preview:
        return
    if git('ls-remote', 'origin', 'refs/heads/deploy/homelab').split()[0] != sha:
        raise CheckFailed('Deployment changed. Repeat preview.')
    for obj in missing:
        k.run('create', '-f', '-', input=json.dumps(obj))
    for _ in range(150):
        try:
            if flux_revision(k) == sha:
                return verify(k)
        except (KeyError, CheckFailed):
            pass
        time.sleep(5)
    raise CheckFailed('Sync timed out. Inspect make flux-status.')


def doctor(k, role, phase):
    server = json.loads(k.run('version', '-o', 'json'))
    expect('K3s', server['serverVersion']['gitVersion'], REQ['k3s'])
    expect('kubectl', server['clientVersion']['gitVersion'].split('+')[0], REQ['kubectl'])
    if role == 'gpu':
        gpu = REQ['gpu']
        expect('driver', local('nvidia-smi', '--query-gpu=driver_version', '--format=csv,noheader').splitlines()[0], gpu['driver'])
        expect('toolkit', local('nvidia-ctk', '--version').splitlines()[0].split()[-1], gpu['toolkit'])
        if phase == 'post':
            ds = lookup(k, 'daemonset', 'nvidia-device-plugin-daemonset', 'kube-system')
            if not ds or not ds.get('status', {}).get('numberReady'):
                raise CheckFailed('Check device plugin DaemonSet in kube-system.')
            version = ds['spec']['template']['spec']['containers'][0]['image'].split(':')[-1]
            expect('device plugin', version, gpu['device_plugin'])
    if role != 'cpu-agent':
        expect('flux CLI', local('flux', 'version', '--client').split()[-1], FLUX['cli'])
        if phase == 'post':
            check(k)
            print('Flux revision', flux_revision(k))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    add_cluster_args(parser)
    parser.add_argument('action', choices=['install', 'check', 'enable', 'preview', 'doctor'])
    parser.add_argument('--role', choices=['server', 'cpu-agent', 'gpu'], default='server')
    parser.add_argument('--phase', choices=['pre', 'post'], default='post')
    args = parser.parse_args()
    kube = Kubectl(args)
    try:
        if args.action == 'doctor':
            doctor(kube, args.role, args.phase)
        elif args.action == 'preview':
            enable(kube, True)
        else:
            {'install': install, 'check': check, 'enable': enable}[args.action](kube)
    except CheckFailed as exc:
        sys.exit(str(exc))
    except (RuntimeError, KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f'{args.action} failed ({type(exc).__name__}). Check RBAC, context, CRDs and make flux-status.')
