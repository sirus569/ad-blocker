"""`kas-control`: run the control app on 127.0.0.1 (port from settings.json).

If a control app already answers on that port, print its address and exit:
opening the app again finds the running one.
"""
import argparse
import json
import sys
import urllib.request

import uvicorn

from .app import create_app
from .chromes import Chromes
from .settings import read_settings
from .supervisor import Supervisor


def already_running(url):
    try:
        with urllib.request.urlopen(f'{url}/api/state', timeout=1) as r:
            return bool(json.load(r).get('ok'))
    except (OSError, ValueError):
        return False


def main(argv=None):
    settings = read_settings()
    ap = argparse.ArgumentParser(description='Kid Ad Shield control app')
    ap.add_argument('--port', type=int, default=settings.control_port,
                    help=f'port on 127.0.0.1 (default {settings.control_port}, from settings.json)')
    args = ap.parse_args(argv)
    url = f'http://127.0.0.1:{args.port}'

    if already_running(url):
        print(f'The control app is already running: {url}')
        return 0

    supervisor = Supervisor(settings)
    chromes = Chromes(settings)
    app = create_app(settings, supervisor, chromes)
    print(f'Kid Ad Shield control app ({settings.env}) on {url}', flush=True)
    print(f'Server: port {settings.server_port}, data folder {settings.data_dir}', flush=True)
    print(f'Chrome: {chromes.chrome or "not found"}', flush=True)
    if supervisor.alive():
        print(f'Found the server already running (pid {supervisor.pid}); watching it.', flush=True)
    uvicorn.run(app, host='127.0.0.1', port=args.port, log_level='warning')
    if supervisor.alive():
        print(f'The server is still running (pid {supervisor.pid}). '
              'Start the control app again to see it or stop it.', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
