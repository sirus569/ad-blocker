import os
import signal
import subprocess
import sys

import pytest

from conftest import wait_for
from kas_control.supervisor import StartRefused, Supervisor, answers_health


@pytest.fixture
def sup(settings):
    s = Supervisor(settings, inhibit=False)
    yield s
    s.stop()


def console_text(s):
    return '\n'.join(line['text'] for line in s.console()['lines'])


def test_start_stop(sup, settings):
    assert sup.info()['state'] == 'stopped'
    info = sup.start()
    assert info['state'] == 'running' and info['pid']
    assert wait_for(lambda: answers_health(settings.server_url))
    assert wait_for(lambda: 'Kid Ad Shield server (' in console_text(sup))
    assert (settings.data_dir / 'control-server.json').exists()
    log = settings.data_dir / 'logs'
    assert any(p.name.startswith('console-') for p in log.iterdir())

    info = sup.stop()
    assert info['state'] == 'stopped' and info['exit_code'] is None
    assert not answers_health(settings.server_url)
    assert not (settings.data_dir / 'control-server.json').exists()
    assert wait_for(lambda: 'stopping' in console_text(sup))


def test_log_only_flag(sup, settings):
    assert sup.start(log_only=True)['log_only']
    assert wait_for(lambda: '[log-only]' in console_text(sup))


def test_refuses_second_start(sup, settings):
    sup.start()
    with pytest.raises(StartRefused, match='already running'):
        sup.start()


def test_refuses_when_port_answers(sup, settings):
    other = subprocess.Popen([sys.executable, str(settings.server_script), '--port', str(settings.server_port),
                              '--data-dir', str(settings.data_dir)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert wait_for(lambda: answers_health(settings.server_url))
        with pytest.raises(StartRefused, match='Another server'):
            sup.start()
    finally:
        other.terminate()
        other.wait()


def test_crash_is_reported(sup, settings):
    sup.start()
    assert wait_for(lambda: answers_health(settings.server_url))
    os.kill(sup.pid, signal.SIGKILL)
    assert wait_for(lambda: sup.info()['state'] == 'exited')
    assert sup.info()['exit_code'] == -signal.SIGKILL


def test_new_control_app_adopts_running_server(settings):
    first = Supervisor(settings, inhibit=False)
    first.start()
    assert wait_for(lambda: answers_health(settings.server_url))
    pid = first.pid
    # The control app quits; the server keeps going. A new one finds it.
    second = Supervisor(settings, inhibit=False)
    try:
        assert second.alive() and second.pid == pid
        assert wait_for(lambda: 'Kid Ad Shield server' in console_text(second))
        assert second.stop()['state'] == 'stopped'
        assert not answers_health(settings.server_url)
        first.proc.wait(timeout=5)   # reap it in this test process
    finally:
        second.stop()


def test_stale_state_file_is_ignored(settings):
    settings.data_dir.mkdir(parents=True)
    (settings.data_dir / 'control-server.json').write_text('{"pid": %d, "log_file": null}' % os.getpid())
    s = Supervisor(settings, inhibit=False)   # our own pid isn't a server.py
    assert not s.alive()
    assert not (settings.data_dir / 'control-server.json').exists()
