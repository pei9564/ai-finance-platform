"""Hosted disposable cluster only. Reconcile real history at zero replicas."""
import json
import os
import subprocess
import time

import yaml


def cmd(*args, body=None):
    return subprocess.check_output(args, input=body, text=True).strip()


def kubectl(*args, body=None):
    return cmd('kubectl', '-n', 'flux-system', *args, body=body)


def wait_for(kind, name, sha, path):
    for _ in range(90):
        status = json.loads(kubectl('get', kind, name, '-o', 'json')).get('status', {})
        revision = status
        for key in path:
            revision = revision.get(key, {})
        if (str(revision).endswith(sha) and any(c['type'] == 'Ready' and c['status'] == 'True'
                                               for c in status.get('conditions', []))):
            return
        time.sleep(2)
    raise RuntimeError(f'{kind} did not reconcile {sha}')


def drill():
    if os.getenv('RUNNER_ENVIRONMENT') != 'github-hosted' or os.getenv('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Disposable GitHub-hosted runners only')
    with open('k8s/gitops/homelab.yaml') as f:
        source, apps, _ = yaml.safe_load_all(f)
    name = 'history-drill'
    source['metadata']['name'] = apps['metadata']['name'] = name
    apps['spec']['sourceRef']['name'] = name
    del apps['spec']['dependsOn']
    apps['spec']['wait'] = False
    apps['spec']['patches'] = [{'target': {'kind': 'Deployment'},
                               'patch': '- op: replace\n  path: /spec/replicas\n  value: 0'}]
    latest = 'c7226650847c3a8a7f9bb9bed7f61862952b5549'
    previous = 'cc241cce567e521ad63b0748b4f7b9b0db7b2645'
    ks = 'kustomizations.kustomize.toolkit.fluxcd.io'
    for index, revision in enumerate((latest, previous, latest)):
        if index:
            kubectl('patch', ks, name, '--type=merge', '-p', '{"spec":{"suspend":true}}')
        source['spec']['ref'] = {'commit': revision}
        kubectl('apply', '-f', '-', body=json.dumps(source))
        wait_for('gitrepositories.source.toolkit.fluxcd.io', name, revision, ['artifact', 'revision'])
        if not index:
            kubectl('apply', '-f', '-', body=json.dumps(apps))
        else:
            kubectl('patch', ks, name, '--type=merge', '-p', '{"spec":{"suspend":false}}')
        wait_for(ks, name, revision, ['lastAppliedRevision'])
        release = json.loads(cmd('git', 'show', revision + ':release.json'))
        for service, deployment in [('scraper', 'finance-scraper-service'), ('stt-worker', 'stt-ai-worker')]:
            spec = json.loads(cmd('kubectl', '-n', 'finance', 'get', 'deploy', deployment, '-o', 'json'))['spec']
            image = spec['template']['spec']['containers'][0]['image']
            if spec['replicas'] or not image.endswith('@' + release[service]['digest']):
                raise RuntimeError('Unexpected deployment ' + deployment)
        print('Flux history PASS', revision, flush=True)


if __name__ == '__main__':
    drill()
