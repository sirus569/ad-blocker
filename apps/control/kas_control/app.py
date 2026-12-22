"""The control app's HTTP API and dashboard.

The dashboard only talks to this origin: the backend reads the server's
/status and /events itself and passes them on. Endpoints that start or stop
things accept only same-origin JSON POSTs, so no other web page can press Stop.
"""
import json
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .chromes import Chromes
from .settings import Settings
from .supervisor import StartRefused, Supervisor

WEB_DIST = Path(__file__).resolve().parents[1] / 'web' / 'dist'


def fetch_json(url, timeout=1.0):
    """GET a JSON document from the server, or None if it doesn't answer."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


class StartBody(BaseModel):
    log_only: bool = False


def create_app(settings: Settings, supervisor: Supervisor, chromes: Chromes) -> FastAPI:
    app = FastAPI(title='Kid Ad Shield control', docs_url=None, redoc_url=None, openapi_url=None)
    own_origins = {settings.control_url, f'http://localhost:{settings.control_port}'}

    def same_origin(request: Request):
        origin = request.headers.get('origin')
        ctype = request.headers.get('content-type') or ''
        if (origin is not None and origin not in own_origins) or not ctype.startswith('application/json'):
            raise HTTPException(403, 'same-origin JSON requests only')

    @app.get('/api/state')
    def state():
        server = supervisor.info()
        status = fetch_json(f'{settings.server_url}/status')
        if server['state'] != 'running' and status is not None:
            server['state'] = 'external'   # a server we didn't start (a terminal) holds the port
        return {'ok': True, 'env': settings.env, 'server_port': settings.server_port,
                'server': server, 'status': status, 'chromes': chromes.info()}

    @app.get('/api/events')
    def events(since: int = 0):
        got = fetch_json(f'{settings.server_url}/events?since={since}')
        return got if got is not None else {'ok': False, 'seq': since, 'events': []}

    @app.get('/api/template')
    def template(name: str):
        # The learned logo for a program, for the dashboard's logo picture.
        got = fetch_json(f'{settings.server_url}/template?name={urllib.parse.quote(name)}')
        return got if got is not None else {'ok': False, 'error': 'server not answering'}

    @app.get('/api/console')
    def console(since: int = 0):
        return supervisor.console(since)

    @app.post('/api/server/start', dependencies=[Depends(same_origin)])
    def start(body: StartBody):
        try:
            return {'ok': True, 'server': supervisor.start(body.log_only)}
        except StartRefused as e:
            raise HTTPException(409, str(e))

    @app.post('/api/server/stop', dependencies=[Depends(same_origin)])
    def stop():
        # The kill switch: the server first (the TV uncovers), then the detector Chrome.
        server = supervisor.stop()
        return {'ok': True, 'server': server, 'detector': chromes.close_detector()}

    @app.post('/api/quit', dependencies=[Depends(same_origin)])
    def quit_app():
        # Only with the server stopped: the server would keep running unwatched otherwise.
        if supervisor.alive():
            raise HTTPException(409, 'Stop the server first.')
        quit_hook = getattr(app.state, 'quit', None)
        if quit_hook is None:
            raise HTTPException(501, 'Quit is not available here.')
        quit_hook()
        return {'ok': True}

    @app.post('/api/chromes/open', dependencies=[Depends(same_origin)])
    def open_chromes():
        got = chromes.open()
        if not got['ok']:
            raise HTTPException(409, got['error'])
        return got

    if (WEB_DIST / 'index.html').exists():
        app.mount('/', StaticFiles(directory=WEB_DIST, html=True), name='web')
    else:
        @app.get('/', response_class=HTMLResponse)
        def placeholder():
            return ('<!doctype html><title>Kid Ad Shield</title><p>The dashboard isn\'t built yet '
                    '(<code>apps/control/web</code>). The API is at <code>/api/state</code>.</p>')

    return app

