"""Create a fast-forward application rollback without reverting schema or config."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

if __package__:
    from .promote_homelab import BRANCH, TARGETS, git
else:
    from promote_homelab import BRANCH, TARGETS, git

BASELINE = '0c333e020e509681d103da88effe8253fa0734b0'
REF = 'refs/heads/' + BRANCH


def sha(value):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{40}', value):
        raise ValueError('Expected a full lowercase commit ID')
    return value


def ancestor(older, newer):
    if subprocess.run(['git', 'merge-base', '--is-ancestor', sha(older), sha(newer)]).returncode:
        raise ValueError('Commit outside allowed history')


def read_release(commit):
    state = json.loads(git('show', commit + ':release.json'))
    if set(state) != {*TARGETS, 'database'}:
        raise ValueError('Unexpected release keys')
    objects = {}
    for service, entry in state.items():
        if set(entry) != {'digest', 'source'} or not re.fullmatch('sha256:[0-9a-f]{64}', entry['digest']):
            raise ValueError('Invalid release record')
        ancestor(BASELINE, entry['source'])
        ancestor(entry['source'], git('rev-parse', 'origin/main'))
        if service == 'database':
            path, name = 'migration/job.json', 'alembic'
        else:
            deployment, name = TARGETS[service]
            path = deployment + '.json'
        obj = json.loads(git('show', commit + ':' + path))
        containers = obj['spec']['template']['spec']['containers']
        if (len(containers) != 1 or containers[0]['name'] != name or
                containers[0]['image'] != 'ghcr.io/pei9564/ai-finance-platform/' + service + '@' + entry['digest']):
            raise ValueError(f'Invalid {service} manifest')
        objects[path] = obj
    return state, objects


def rollback(target, expected, apply=False):
    sha(target)
    sha(expected)
    git('fetch', '-q', 'origin', REF)
    if git('rev-parse', 'FETCH_HEAD') != expected:
        raise ValueError('Head changed. Review a new preview.')
    ancestor(target, expected)
    current, files = read_release(expected)
    old, _ = read_release(target)
    trees = {git('rev-parse', release['database']['source'] + ':database/migrations')
             for release in (current, old)}
    if len(trees) != 1:
        raise ValueError('Schema changes require manual compatibility review')
    del files['migration/job.json']
    changed = False
    for service, (deployment, _) in TARGETS.items():
        entry = old[service]
        previous = current[service]['digest']
        print(service, previous, '->', entry['digest'])
        if previous != entry['digest']:
            changed = True
            current[service] = entry
            container = files[deployment + '.json']['spec']['template']['spec']['containers'][0]
            container['image'] = container['image'].split('@')[0] + '@' + entry['digest']
    if not changed or not apply:
        return
    files['release.json'] = current
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / 'index'))
        git('read-tree', expected, env=env)
        for path, data in files.items():
            blob = git('hash-object', '-w', '--stdin', input=json.dumps(data, indent=2) + '\n')
            git('update-index', '--cacheinfo', f'100644,{blob},{path}', env=env)
        tree = git('write-tree', env=env)
    new = git('-c', 'user.name=github-actions[bot]', '-c',
              'user.email=41898282+github-actions[bot]@users.noreply.github.com',
              'commit-tree', tree, '-p', expected, '-m', f'Rollback application images to {target} from {expected}')
    git('push', 'origin', new + ':' + REF)
    print('Published', new)
    return new


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('target')
    parser.add_argument('expected')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    rollback(args.target, args.expected, args.apply)
