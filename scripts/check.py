#!/usr/bin/env python3
"""Checks one copy of Kid Ad Shield (the repo, or a release being installed).

  python3 scripts/check.py

- Python files compile, JSON files parse, shell scripts pass `bash -n`,
  extension JavaScript passes `node --check` (skipped when Node isn't installed).
- The root settings.json and the extension's settings.json agree.
- Smoke test: starts server.py on a free port with a temporary data folder,
  checks /health, the seeded logo templates, /status and /events, then stops it.
- The control app's tests (apps/control, pytest through uv; skipped without uv).
- The dashboard (apps/control/web) typechecks, passes its tests (Vitest) and
  builds, into a temporary folder (skipped without Node or before `npm ci`).

Exits non-zero on the first kind of failure it finds. Standard library only.
"""
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
failures = []


def fail(msg):
    failures.append(msg)
    print(f'  FAIL {msg}')


def rel(p):
    return os.path.relpath(p, ROOT)


def check_python():
    for p in sorted(glob.glob(os.path.join(ROOT, 'apps/server/*.py')) + glob.glob(os.path.join(ROOT, 'scripts/*.py'))
                    + [p for p in glob.glob(os.path.join(ROOT, 'apps/control/**/*.py'), recursive=True)
                       if '/.venv/' not in p]):
        try:
            with open(p) as f:
                compile(f.read(), p, 'exec')   # syntax only; writes no .pyc
        except SyntaxError as e:
            fail(f'{rel(p)}:{e.lineno}: {e.msg}')


def check_json():
    files = ['settings.json', 'apps/extension/settings.json', 'apps/extension/manifest.json',
             'apps/server/trivia.json'] + [rel(p) for p in glob.glob(os.path.join(ROOT, 'apps/server/templates/*.json'))]
    for f in files:
        try:
            with open(os.path.join(ROOT, f)) as fh:
                json.load(fh)
        except (OSError, ValueError) as e:
            fail(f'{f}: {e}')


def check_settings():
    try:
        with open(os.path.join(ROOT, 'settings.json')) as f:
            root = json.load(f)
        with open(os.path.join(ROOT, 'apps/extension/settings.json')) as f:
            ext = json.load(f)
    except (OSError, ValueError):
        return   # already reported by check_json
    for key in ('env', 'server_port', 'control_port', 'data_dir', 'chrome_tv_profile', 'chrome_detector_profile'):
        if key not in root:
            fail(f'settings.json: missing "{key}"')
    for key in ('env', 'server_port'):
        if ext.get(key) != root.get(key):
            fail(f'apps/extension/settings.json "{key}" is {ext.get(key)!r}, settings.json has {root.get(key)!r}')


def check_shell():
    for p in sorted(glob.glob(os.path.join(ROOT, 'scripts/*.sh'))):
        r = subprocess.run(['bash', '-n', p], capture_output=True, text=True)
        if r.returncode:
            fail(f'{rel(p)}: {r.stderr.strip()}')


def check_js():
    node = shutil.which('node')
    if not node:
        print('  skip JavaScript syntax (Node not installed)')
        return
    for p in sorted(glob.glob(os.path.join(ROOT, 'apps/extension/*.js'))):
        r = subprocess.run([node, '--check', p], capture_output=True, text=True)
        if r.returncode:
            fail(f'{rel(p)}: {r.stderr.strip()}')


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def get(port, path):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=2) as r:
        return json.load(r)


def smoke_test():
    port = free_port()
    data = tempfile.mkdtemp(prefix='kas-check-')
    server = os.path.join(ROOT, 'apps/server/server.py')
    proc = subprocess.Popen([sys.executable, '-u', server, '--port', str(port), '--data-dir', data],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(50):
            try:
                if get(port, '/health').get('ok'):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            fail('server did not answer /health within 5 s')
            return
        seeds = len(glob.glob(os.path.join(ROOT, 'apps/server/templates/*.json')))
        got = len(get(port, '/templates')['templates'])
        if got != seeds:
            fail(f'server lists {got} logo templates, expected the {seeds} shipped ones')
        st = get(port, '/status')
        if not st.get('ok') or not {'detector', 'tv', 'lead_s', 'breaks'} <= set(st):
            fail(f'/status is missing fields: {st}')
        if not get(port, '/events?since=0').get('ok'):
            fail('/events did not answer ok')
    finally:
        proc.terminate()
        out, _ = proc.communicate(timeout=5)
        shutil.rmtree(data, ignore_errors=True)
        if failures:
            print('  server output:\n    ' + '\n    '.join(out.strip().splitlines()))


def control_tests():
    uv = shutil.which('uv')
    if not uv:
        print('  skip control app tests (uv not installed)')
        return
    r = subprocess.run([uv, 'run', '--frozen', '--project', 'apps/control', 'pytest', '-q'],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        fail('control app tests:\n    ' + '\n    '.join((r.stdout + r.stderr).strip().splitlines()[-30:]))
    else:
        print('  ' + (r.stdout.strip().splitlines() or [''])[-1])


def check_web():
    web = os.path.join(ROOT, 'apps/control/web')
    npm = shutil.which('npm')
    if not npm:
        print('  skip dashboard (Node not installed)')
        return
    if not os.path.isdir(os.path.join(web, 'node_modules')):
        print('  skip dashboard (run `npm ci` in apps/control/web first)')
        return
    out = tempfile.mkdtemp(prefix='kas-web-')
    try:
        for label, cmd in (('typecheck', [npm, 'run', '--silent', 'typecheck']),
                           ('tests', [npm, 'run', '--silent', 'test']),
                           ('build', [npm, 'exec', '--', 'vite', 'build', '--logLevel', 'warn',
                                      '--outDir', out, '--emptyOutDir'])):
            r = subprocess.run(cmd, cwd=web, capture_output=True, text=True)
            if r.returncode:
                fail(f'dashboard {label}:\n    ' + '\n    '.join((r.stdout + r.stderr).strip().splitlines()[-30:]))
                return
        if not os.path.exists(os.path.join(out, 'index.html')):
            fail('dashboard build wrote no index.html')
    finally:
        shutil.rmtree(out, ignore_errors=True)


def main():
    print(f'Checking {ROOT}')
    for step in (check_python, check_json, check_settings, check_shell, check_js, smoke_test, control_tests, check_web):
        print(f'- {step.__name__.replace("_", " ")}')
        step()
    if failures:
        print(f'{len(failures)} problem(s).')
        return 1
    print('All checks passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
