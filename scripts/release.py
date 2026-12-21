#!/usr/bin/env python3
"""Makes a release: a version bump commit and a vX.Y.Z tag on main, pushed to origin.

  python3 scripts/release.py 2.2.0 [--no-push]

Works on any dev machine (Mac or ThinkPad). Refuses unless the tree is clean,
the branch is main, the tag is new and scripts/check.py passes. The one version
number lives in apps/extension/manifest.json. Install the release on the home
theater ThinkPad with `just install v2.2.0`. Standard library only.
"""
import argparse
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(REPO, 'apps', 'extension', 'manifest.json')


def git(*args, check=True):
    return subprocess.run(['git', '-C', REPO, *args], check=check, capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser(description='Tag a Kid Ad Shield release.')
    ap.add_argument('version', help='X.Y.Z')
    ap.add_argument('--no-push', action='store_true', help='commit and tag here only')
    args = ap.parse_args()
    v, tag = args.version, f'v{args.version}'

    problems = []
    if not re.fullmatch(r'\d+\.\d+\.\d+', v):
        problems.append(f'version must look like 2.2.0, not "{v}"')
    if git('branch', '--show-current').stdout.strip() != 'main':
        problems.append('releases are made from main')
    if git('status', '--porcelain').stdout.strip():
        problems.append('the working tree has uncommitted changes')
    if git('rev-parse', '--verify', '--quiet', f'refs/tags/{tag}', check=False).returncode == 0:
        problems.append(f'tag {tag} already exists')
    if problems:
        print('Refused: ' + '; '.join(problems) + '.')
        return 1

    if subprocess.run([sys.executable, os.path.join(REPO, 'scripts', 'check.py')]).returncode:
        print('Refused: checks failed.')
        return 1

    with open(MANIFEST) as f:
        text = f.read()
    old = json.loads(text)['version']
    if old != v:
        new_text, n = re.subn(r'("version"\s*:\s*)"[^"]*"', rf'\g<1>"{v}"', text, count=1)
        assert n == 1
        with open(MANIFEST, 'w') as f:
            f.write(new_text)
        git('commit', '-q', '-m', f'Release {v}', '--', MANIFEST)
        print(f'Version {old} -> {v}, committed.')
    git('tag', '-a', tag, '-m', f'Kid Ad Shield {v}')
    print(f'Tagged {tag}.')

    if args.no_push:
        print(f'Not pushed. Later: git push origin main {tag}')
    else:
        r = git('push', 'origin', 'main', tag, check=False)
        if r.returncode:
            print(f'Push failed (the tag is still here): {r.stderr.strip()}')
            return 1
        print(f'Pushed main and {tag} to origin.')
    print(f'Install it on the home theater ThinkPad: just install {tag}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
