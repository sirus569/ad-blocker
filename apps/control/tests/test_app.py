import os
import signal

import pytest
from fastapi.testclient import TestClient

from conftest import wait_for
from kas_control.app import create_app
from kas_control.chromes import Chromes
from kas_control.supervisor import Supervisor, answers_health


@pytest.fixture
def env(settings, fake_chrome):
    sup = Supervisor(settings, inhibit=False)
    chromes = Chromes(settings, chrome=fake_chrome)
    client = TestClient(create_app(settings, sup, chromes))
    yield settings, sup, client
    sup.stop()
    chromes.close_detector()
    for pid, _ in chromes.tv():
        os.kill(pid, signal.SIGTERM)


JSON = {'content-type': 'application/json'}


def test_state_when_stopped(env):
    settings, _, client = env
    st = client.get('/api/state').json()
    assert st['ok'] and st['env'] == 'test'
    assert st['server']['state'] == 'stopped' and st['status'] is None
    assert client.get('/api/events').json()['ok'] is False


def test_start_status_events_stop(env):
    settings, sup, client = env
    r = client.post('/api/server/start', json={'log_only': True})
    assert r.status_code == 200 and r.json()['server']['log_only']
    assert wait_for(lambda: answers_health(settings.server_url))

    st = client.get('/api/state').json()
    assert st['server']['state'] == 'running'
    assert st['status']['ok'] and st['status']['log_only'] is True
    assert client.get('/api/events?since=0').json()['ok']
    assert wait_for(lambda: client.get('/api/console').json()['lines'])

    assert client.post('/api/server/start', json={}).status_code == 409
    r = client.post('/api/server/stop', headers=JSON)
    assert r.status_code == 200 and r.json()['server']['state'] == 'stopped'
    assert client.get('/api/state').json()['status'] is None


def test_console_since(env):
    _, sup, client = env
    sup.start()
    assert wait_for(lambda: client.get('/api/console').json()['seq'] >= 2)
    seq = client.get('/api/console').json()['seq']
    assert all(line['seq'] > seq - 1 for line in client.get(f'/api/console?since={seq - 1}').json()['lines'])


@pytest.mark.parametrize('headers', [
    {'content-type': 'text/plain'},                                         # a plain form/fetch from anywhere
    {'content-type': 'application/json', 'origin': 'http://evil.example'},  # another site
    {},
])
def test_posts_need_same_origin_json(env, headers):
    _, sup, client = env
    for path in ('/api/server/start', '/api/server/stop'):
        assert client.post(path, content='{}', headers=headers).status_code == 403
    assert not sup.alive()


def test_own_origin_allowed(env):
    settings, sup, client = env
    r = client.post('/api/server/start', json={}, headers={'origin': settings.control_url})
    assert r.status_code == 200 and sup.alive()


def test_external_server_shown(env):
    import subprocess
    import sys
    settings, _, client = env
    other = subprocess.Popen([sys.executable, str(settings.server_script), '--port', str(settings.server_port),
                              '--data-dir', str(settings.data_dir)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert wait_for(lambda: answers_health(settings.server_url))
        assert client.get('/api/state').json()['server']['state'] == 'external'
    finally:
        other.terminate()
        other.wait()


def test_placeholder_page(env):
    _, _, client = env
    r = client.get('/')
    assert r.status_code == 200 and 'Kid Ad Shield' in r.text


def test_open_chromes_and_stop_closes_detector(env):
    settings, sup, client = env
    assert client.get('/api/state').json()['chromes']['detector']['open'] is False
    assert client.post('/api/chromes/open', json={}).status_code == 200
    assert wait_for(lambda: client.get('/api/state').json()['chromes']['detector']['open'])
    ch = client.get('/api/state').json()['chromes']
    assert ch['tv']['open'] and ch['detector']['gpu_off'] is True

    sup.start()
    r = client.post('/api/server/stop', json={}).json()
    assert r['server']['state'] == 'stopped' and r['detector']['closed']
    ch = client.get('/api/state').json()['chromes']
    assert ch['detector']['open'] is False and ch['tv']['open'] is True   # the TV stays


def test_open_chromes_needs_same_origin(env):
    _, _, client = env
    assert client.post('/api/chromes/open', content='{}', headers={'content-type': 'text/plain'}).status_code == 403
    assert client.get('/api/state').json()['chromes']['tv']['open'] is False


def test_quit_only_with_server_stopped(env):
    settings, sup, client = env
    quits = []
    client.app.state.quit = lambda: quits.append(1)
    sup.start()
    assert client.post('/api/quit', json={}).status_code == 409 and not quits
    sup.stop()
    assert client.post('/api/quit', content='{}', headers={'content-type': 'text/plain'}).status_code == 403
    assert client.post('/api/quit', json={}).status_code == 200 and quits == [1]


def test_template(env):
    settings, sup, client = env
    assert client.get('/api/template?name=ESPN').json()['ok'] is False   # server stopped
    sup.start()
    assert wait_for(lambda: answers_health(settings.server_url))
    # A new data folder starts with the shipped templates; names go through the URL quoted.
    t = client.get('/api/template', params={'name': 'NBC - WNBA'}).json()['template']
    assert t['corner'] in (0, 1, 2, 3) and t['mask'] and t['cropW'] > t['w']
    assert client.get('/api/template?name=nothing%20saved').json() == {'ok': True, 'template': None}
