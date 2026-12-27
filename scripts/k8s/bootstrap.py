"""Create missing infrastructure only. Never reconcile application templates."""
import argparse
import json
from pathlib import Path
import sys

import yaml
from scripts.common.kubectl import Kubectl, add_cluster_args

ROOT = Path(__file__).resolve().parents[2]
ALLOWED = {('Namespace', 'finance'), ('PersistentVolumeClaim', 'stt-uploads'),
           ('StatefulSet', 'postgres'), ('Deployment', 'redis'),
           *(('Service', n) for n in ('postgres', 'redis', 'finance-scraper-service', 'stt-ai-worker'))}


def bootstrap(kube):
    crd = 'kustomizations.kustomize.toolkit.fluxcd.io'
    if kube.run('get', 'crd', crd, '--ignore-not-found', '-o', 'name').strip():
        for owner in ('finance-homelab', 'finance-schema'):
            if kube.run('get', crd, owner, '-n', 'flux-system', '--ignore-not-found', '-o', 'name').strip():
                raise RuntimeError(f'{owner} exists (including suspended). Use GitOps.')
    objects = {}
    for obj in yaml.safe_load_all(kube.run('kustomize', str(ROOT / 'k8s/base'))):
        key = obj['kind'], obj['metadata']['name']
        if key in ALLOWED:
            objects[key] = obj
    if objects.keys() != ALLOWED:
        raise RuntimeError('Incomplete infrastructure render.')
    for key, obj in objects.items():
        body = json.dumps(obj)
        if not kube.run('get', '-f', '-', '--ignore-not-found', '-o', 'name', input=body).strip():
            print(kube.run('create', '-f', '-', input=body).strip())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    add_cluster_args(parser)
    try:
        bootstrap(Kubectl(parser.parse_args()))
    except (RuntimeError, OSError) as exc:
        sys.exit(f'Bootstrap stopped. Check context and permissions. {exc}')
