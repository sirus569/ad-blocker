"""`kas-control`: run the control app on 127.0.0.1 (port from settings.json).

  kas-control          run it (dev: `just control`)
  kas-control --open   also open the dashboard window (the app-grid icon, `just prod-control`)

If a control app already answers on that port, it isn't started twice: with
--open, a new dashboard window opens on the running one.
"""
import argparse
import json
import sys
import threading
import time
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
    ap.add_argument('--open', action='store_true', help='open the dashboard in a Chrome app window')
    args = ap.parse_args(argv)
    url = f'http://127.0.0.1:{args.port}'
    chromes = Chromes(settings)

    if already_running(url):
        print(f'The control app is already running: {url}')
        if args.open:
            chromes.open_dashboard(url)
        return 0

    supervisor = Supervisor(settings)
    app = create_app(settings, supervisor, chromes)
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=args.port, log_level='warning'))
    app.state.quit = lambda: setattr(server, 'should_exit', True)

    if args.open:
        def open_when_up():
            for _ in range(100):
                if already_running(url):
                    chromes.open_dashboard(url)
                    return
                time.sleep(0.1)
        threading.Thread(target=open_when_up, daemon=True).start()

    print(f'Kid Ad Shield control app ({settings.env}) on {url}', flush=True)
    print(f'Server: port {settings.server_port}, data folder {settings.data_dir}', flush=True)
    print(f'Chrome: {chromes.chrome or "not found"}', flush=True)
    if supervisor.alive():
        print(f'Found the server already running (pid {supervisor.pid}); watching it.', flush=True)
    server.run()
    if supervisor.alive():
        print(f'The server is still running (pid {supervisor.pid}). '
              'Start the control app again to see it or stop it.', flush=True)
    else:
        print('Control app stopped.', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
