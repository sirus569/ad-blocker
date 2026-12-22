#!/usr/bin/env python3
"""Installs Kid Ad Shield releases as prod, outside the repo.

  python3 scripts/install.py install v2.2.0 [--force]  # a release tag
  python3 scripts/install.py rollback [2.1.0]          # back to the previous (or a given) release
  python3 scripts/install.py list
  python3 scripts/install.py import-data DIR           # one time: copy an old data folder in

Layout (PREFIX = ~/.local/share/kid-ad-shield, or $KAS_PREFIX for tests):

  PREFIX/releases/<version>/   the tag's files, with the prod settings.json written in
  PREFIX/current               link to the release in use; prod runs from here
  PREFIX/extension/            copy of current's extension: Load unpacked from here
  PREFIX/data/                 prod DB, logs, logo templates (only the prod server writes it)
  PREFIX/installs.log          one line per install or rollback

The extension gets a plain folder of its own (not a path through the `current`
link), so a Reload in chrome://extensions always picks up the release in use.
Install and rollback refuse while the prod server is running, so a game never
sees half-changed files; a prod control app with the server stopped is asked to
quit first. Standard library only.

The control app (apps/control) is set up in each release: its dashboard is built
(npm ci, npm run build; Node from PATH or nvm) and checked before the release
moves into place, then its Python environment is made where it will run
(uv sync --no-dev: a virtualenv can't be moved). On Linux, install writes the
app-grid entry ~/.local/share/applications/kid-ad-shield.desktop (or
$KAS_APPLICATIONS for tests), which opens the dashboard of `current`.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = os.path.abspath(os.path.expanduser(os.environ.get('KAS_PREFIX', '~/.local/share/kid-ad-shield')))
RELEASES = os.path.join(PREFIX, 'releases')
CURRENT = os.path.join(PREFIX, 'current')
EXTENSION = os.path.join(PREFIX, 'extension')
DATA = os.path.join(PREFIX, 'data')
LOG = os.path.join(PREFIX, 'installs.log')
KEEP = 3   # releases kept on disk (the one in use always stays)

PROD_PORT = 8787
PROD_CONTROL_PORT = 8786
APPLICATIONS = os.path.abspath(os.path.expanduser(os.environ.get('KAS_APPLICATIONS', '~/.local/share/applications')))
DESKTOP_FILE = os.path.join(APPLICATIONS, 'kid-ad-shield.desktop')


def prod_settings():
    """What makes an installed copy prod. The repo's settings.json is the dev counterpart."""
    return {
        'env': 'prod',
        'server_port': PROD_PORT,
        'control_port': PROD_CONTROL_PORT,
        'data_dir': DATA,
        'chrome_tv_profile': None,                       # your normal Chrome profile
        'chrome_detector_profile': '~/.chrome-detector',
    }


class Refused(Exception):
    pass


def git(*args):
    return subprocess.run(['git', '-C', REPO, *args], check=True, capture_output=True, text=True).stdout.strip()


def write_json(path, obj):
    with open(path, 'w') as f:
        json.dump(obj, f, indent=2)
        f.write('\n')


def current_version():
    return os.path.basename(os.readlink(CURRENT)) if os.path.islink(CURRENT) else None


def answers(url):
    try:
        with urllib.request.urlopen(url, timeout=1) as r:
            return bool(json.load(r).get('ok'))
    except (OSError, ValueError):
        return False


def refuse_if_prod_running():
    if answers(f'http://127.0.0.1:{PROD_PORT}/health'):
        raise Refused(f'the prod server is running (port {PROD_PORT}). Stop it first, '
                      'so a game never runs on half-changed files.')
    control = f'http://127.0.0.1:{PROD_CONTROL_PORT}'
    if answers(f'{control}/api/state'):
        # The server is stopped, so the control app has nothing to watch: ask it to quit.
        req = urllib.request.Request(f'{control}/api/quit', b'{}', {'Content-Type': 'application/json'})
        try:
            urllib.request.urlopen(req, timeout=5).read()
        except OSError as e:
            raise Refused(f'the prod control app is running and did not quit ({e}). '
                          'Quit it (Advanced -> Quit the control app) and try again.')
        for _ in range(50):
            if not answers(f'{control}/api/state'):
                print('Closed the prod control app (open it again from its icon).')
                return
            time.sleep(0.1)
        raise Refused('the prod control app did not quit. Quit it (Advanced -> Quit the control app) and try again.')


def find_uv():
    uv = shutil.which('uv') or os.path.expanduser('~/.local/bin/uv')
    if not os.path.exists(uv):
        raise Refused('uv is not installed (needed for the control app). See README: Tools.')
    return uv


def node_path():
    """PATH with Node on it (from PATH, or nvm's default version)."""
    r = subprocess.run(['bash', '-c', '. "$1" && dirname "$(command -v node)"', '_',
                        os.path.join(REPO, 'scripts', 'node-env.sh')], capture_output=True, text=True)
    if r.returncode:
        raise Refused('Node is not installed (needed to build the dashboard). See README: Tools.')
    return r.stdout.strip() + os.pathsep + os.environ.get('PATH', '')


def run(cmd, cwd, env=None, what=''):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode:
        tail = '\n    '.join((r.stdout + r.stderr).strip().splitlines()[-20:])
        raise Refused(f'{what or " ".join(cmd)} failed:\n    {tail}')


def build_dashboard(release, env):
    web = os.path.join(release, 'apps', 'control', 'web')
    run(['npm', 'ci', '--no-audit', '--no-fund'], web, env, 'npm ci (dashboard)')
    run(['npm', 'run', 'build'], web, env, 'npm run build (dashboard)')


def python_env(release, uv):
    """The control app's virtualenv, made in place (a moved one breaks), without test tools."""
    control = os.path.join(release, 'apps', 'control')
    shutil.rmtree(os.path.join(control, '.venv'), ignore_errors=True)
    run([uv, 'sync', '--frozen', '--no-dev', '--project', control], release, None, 'uv sync (control app)')


def write_desktop_entry():
    """The app-grid icon (Linux): opens the dashboard of whatever release is current."""
    if not sys.platform.startswith('linux'):
        return
    control = os.path.join(CURRENT, 'apps', 'control')
    if not os.path.exists(os.path.join(control, '.venv', 'bin', 'kas-control')):
        if os.path.exists(DESKTOP_FILE):   # a release from before the control app
            os.remove(DESKTOP_FILE)
            print(f'Removed {DESKTOP_FILE} (this release has no control app).')
        return
    os.makedirs(APPLICATIONS, exist_ok=True)
    with open(DESKTOP_FILE, 'w') as f:
        f.write(f'''[Desktop Entry]
Type=Application
Name=Kid Ad Shield
Comment=Cover and mute the TV during commercial breaks
Exec="{control}/.venv/bin/kas-control" --open
Icon={control}/icon.svg
Terminal=false
Categories=AudioVideo;Video;
''')


def history():
    """[(time, action, version, commit)] oldest first."""
    try:
        with open(LOG) as f:
            return [tuple(line.split()) for line in f if line.strip()]
    except FileNotFoundError:
        return []


def log(action, version, commit):
    with open(LOG, 'a') as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {action} {version} {commit}\n")


def use_release(version):
    """Point `current` at a release and copy its extension to PREFIX/extension."""
    target = os.path.join(RELEASES, version)
    link_tmp = CURRENT + '.new'
    if os.path.lexists(link_tmp):
        os.remove(link_tmp)
    os.symlink(os.path.join('releases', version), link_tmp)
    os.replace(link_tmp, CURRENT)                       # atomic switch

    ext_new, ext_old = EXTENSION + '.new', EXTENSION + '.old'
    for p in (ext_new, ext_old):
        shutil.rmtree(p, ignore_errors=True)
    shutil.copytree(os.path.join(target, 'apps', 'extension'), ext_new)
    if os.path.exists(EXTENSION):
        os.rename(EXTENSION, ext_old)
    os.rename(ext_new, EXTENSION)
    shutil.rmtree(ext_old, ignore_errors=True)


def prune():
    """Keep the KEEP most recently used releases, and always the one in use."""
    used = [v for _, _, v, _ in reversed(history())]
    keep = {current_version()}
    for v in used:
        if len(keep) >= KEEP:
            break
        keep.add(v)
    for v in os.listdir(RELEASES):
        if v not in keep and not v.startswith('.'):
            shutil.rmtree(os.path.join(RELEASES, v))
            print(f'Removed old release {v}')


def next_steps(version):
    icon = '\n- Control app: the Kid Ad Shield icon in the app grid (or: just prod-control)' \
        if sys.platform.startswith('linux') else '\n- Control app: just prod-control'
    print(f'''
Kid Ad Shield {version} is installed as prod in {PREFIX}.
- Extension: in BOTH prod Chromes, chrome://extensions -> Kid Ad Shield -> Reload.
  (First time: Load unpacked -> {EXTENSION}, then set the mode: TV Cover, detector Reporter.){icon}
- By hand: just prod-server, just prod-chromes''')


def cmd_install(args):
    tag = args.tag
    refuse_if_prod_running()
    try:
        git('fetch', '--tags', 'origin')
    except subprocess.CalledProcessError as e:
        print(f'(could not fetch from origin, using local tags: {e.stderr.strip()})')
    try:
        commit = git('rev-parse', '--verify', '--quiet', f'refs/tags/{tag}^{{commit}}')
    except subprocess.CalledProcessError:
        raise Refused(f'no tag {tag}. Releases are tags made by `just release X.Y.Z`.')
    version = tag[1:] if tag.startswith('v') else tag

    os.makedirs(RELEASES, exist_ok=True)
    dest = os.path.join(RELEASES, version)
    if os.path.exists(dest) and not args.force:
        raise Refused(f'{version} is already installed. Use `rollback {version}` to switch to it, '
                      'or --force to install it again.')

    # Unpack the tag into a folder next to the releases (same disk, so the final move is a rename).
    work = tempfile.mkdtemp(prefix=f'.incoming-{version}-', dir=RELEASES)
    try:
        archive = subprocess.run(['git', '-C', REPO, 'archive', '--format=tar', commit],
                                 check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            if hasattr(tarfile, 'data_filter'):
                tar.extractall(work, filter='data')
            else:
                tar.extractall(work)

        with open(os.path.join(work, 'apps', 'extension', 'manifest.json')) as f:
            manifest_version = json.load(f)['version']
        if manifest_version != version:
            raise Refused(f'tag {tag} has extension version {manifest_version}; they must match.')

        s = prod_settings()
        write_json(os.path.join(work, 'settings.json'), s)
        write_json(os.path.join(work, 'apps', 'extension', 'settings.json'),
                   {'env': s['env'], 'server_port': s['server_port']})

        has_control = os.path.isdir(os.path.join(work, 'apps', 'control'))
        if has_control:
            uv = find_uv()
            env = dict(os.environ, PATH=os.path.dirname(uv) + os.pathsep + node_path())
            print('Building the dashboard ...')
            build_dashboard(work, env)
        else:
            env = None

        print(f'Checking {tag} ({commit[:8]}) with prod settings ...')
        if subprocess.run([sys.executable, os.path.join(work, 'scripts', 'check.py')], env=env).returncode:
            raise Refused(f'{tag} failed its checks; nothing was changed.')
        if has_control:   # only needed to build and check
            shutil.rmtree(os.path.join(work, 'apps', 'control', 'web', 'node_modules'), ignore_errors=True)

        shutil.rmtree(dest, ignore_errors=True)
        os.rename(work, dest)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    if has_control:
        print('Setting up the control app ...')
        try:
            python_env(dest, uv)   # here, in its final folder: a virtualenv can't be moved
        except Refused:
            shutil.rmtree(dest, ignore_errors=True)
            if current_version() == version:
                raise Refused(f'setting up the control app failed and {version} (in use) was removed. '
                              'Run `just rollback` to an earlier release, or fix it and install again.')
            raise

    os.makedirs(DATA, exist_ok=True)
    use_release(version)
    write_desktop_entry()
    log('install', version, commit)
    prune()
    next_steps(version)


def cmd_rollback(args):
    refuse_if_prod_running()
    now = current_version()
    if args.version:
        target = args.version
    else:
        before = [v for _, _, v, _ in history() if v != now and os.path.isdir(os.path.join(RELEASES, v))]
        if not before:
            raise Refused('no earlier release on disk to go back to.')
        target = before[-1]
    if not os.path.isdir(os.path.join(RELEASES, target)):
        raise Refused(f'release {target} is not on disk. On disk: {", ".join(sorted(os.listdir(RELEASES)))}')
    commit = next((c for _, _, v, c in reversed(history()) if v == target), '?')
    use_release(target)
    write_desktop_entry()
    log('rollback', target, commit)
    print(f'Rolled back from {now} to {target}.')
    next_steps(target)


def cmd_list(_args):
    now = current_version()
    if not os.path.isdir(RELEASES):
        print(f'Nothing installed in {PREFIX}.')
        return
    for v in sorted(v for v in os.listdir(RELEASES) if not v.startswith('.')):
        print(f"{'*' if v == now else ' '} {v}")
    print(f'\nHistory ({LOG}):')
    for t, action, v, c in history()[-10:]:
        print(f'  {t}  {action:8} {v}  {c[:8]}')


def cmd_import_data(args):
    """Copy an old data folder (before 2.2.0 the server kept it in apps/server/) into prod's."""
    import sqlite3
    refuse_if_prod_running()
    src = os.path.abspath(args.dir)
    db_src, db_dst = os.path.join(src, 'kid-ad-shield.db'), os.path.join(DATA, 'kid-ad-shield.db')
    if not os.path.exists(db_src):
        raise Refused(f'no kid-ad-shield.db in {src}')
    if os.path.exists(db_dst):
        raise Refused(f'prod already has a DB ({db_dst}); import is for an empty data folder only.')
    os.makedirs(DATA, exist_ok=True)
    # The SQLite backup API copies a consistent DB, including what is still in the -wal file.
    with sqlite3.connect(db_src) as a, sqlite3.connect(db_dst) as b:
        a.backup(b)
    print(f'DB      -> {db_dst}')
    for name in ('logs', 'templates'):
        if os.path.isdir(os.path.join(src, name)):
            shutil.copytree(os.path.join(src, name), os.path.join(DATA, name), dirs_exist_ok=True)
            print(f'{name:7} -> {os.path.join(DATA, name)}')
    for name in ('config.json', 'breaks.json'):
        if os.path.exists(os.path.join(src, name)):
            shutil.copy2(os.path.join(src, name), DATA)
            print(f'{name:7} -> {DATA}')
    print(f'Imported. {src} is left as it was.')


def main():
    ap = argparse.ArgumentParser(description='Install Kid Ad Shield releases as prod.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('install', help='install a release tag, e.g. v2.2.0')
    p.add_argument('tag')
    p.add_argument('--force', action='store_true', help='reinstall a version that is already on disk')
    p = sub.add_parser('rollback', help='switch back to the previous (or a given) installed release')
    p.add_argument('version', nargs='?')
    sub.add_parser('list', help='installed releases and recent history')
    p = sub.add_parser('import-data', help='one time: copy an old data folder into prod')
    p.add_argument('dir')
    args = ap.parse_args()
    if not re.match(r'^[\w.+-]+$', getattr(args, 'tag', None) or getattr(args, 'version', None) or 'x'):
        ap.error('bad version')
    try:
        {'install': cmd_install, 'rollback': cmd_rollback, 'list': cmd_list,
         'import-data': cmd_import_data}[args.cmd](args)
    except Refused as e:
        print(f'Refused: {e}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
