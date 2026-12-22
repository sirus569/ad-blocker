import os
import signal
import subprocess
from pathlib import Path

import pytest

from conftest import wait_for
from kas_control.chromes import Chromes, has_flag, is_main_chrome, is_normal_profile_chrome, processes


@pytest.fixture
def chromes(settings, fake_chrome):
    c = Chromes(settings, chrome=fake_chrome)
    yield c
    for pid, _ in c.detector() + c.tv():
        os.kill(pid, signal.SIGTERM)


def test_opens_both_with_the_right_flags(chromes, settings):
    got = chromes.open()
    assert got['ok'] and got['done'] == {'tv': 'Opened the TV Chrome.', 'detector': 'Opened the detector Chrome.'}
    assert wait_for(lambda: chromes.detector() and chromes.tv())
    (_, det), = chromes.detector()
    (_, tv), = chromes.tv()
    assert has_flag(det, f'--user-data-dir={settings.chrome_detector_profile}') and has_flag(det, '--disable-gpu')
    assert has_flag(tv, f'--user-data-dir={settings.chrome_tv_profile}') and not has_flag(tv, '--disable-gpu')
    assert tv.endswith('https://tv.youtube.com/')


def test_does_not_open_twice(chromes):
    chromes.open()
    assert wait_for(lambda: chromes.detector() and chromes.tv())
    got = chromes.open()
    assert got['done'] == {'tv': 'The TV Chrome is already open.', 'detector': 'The detector Chrome is already open.'}
    assert len(chromes.detector()) == 1 and len(chromes.tv()) == 1


def test_warns_when_detector_runs_with_gpu(chromes, settings, fake_chrome):
    p = subprocess.Popen([fake_chrome, f'--user-data-dir={settings.chrome_detector_profile}', '--new-window'])
    try:
        assert wait_for(lambda: chromes.detector())
        assert chromes.info()['detector']['gpu_off'] is False
        got = chromes.open()
        assert any('--disable-gpu' in w for w in got['warnings'])
    finally:
        p.terminate()
        p.wait()


def test_close_detector_leaves_tv(chromes):
    chromes.open()
    assert wait_for(lambda: chromes.detector() and chromes.tv())
    assert chromes.close_detector() == {'closed': True, 'was_open': True, 'still_open': False}
    assert not chromes.detector() and chromes.tv()
    assert chromes.close_detector()['was_open'] is False


def test_other_profiles_are_not_matched(chromes, settings, fake_chrome):
    # A profile whose path only starts like the detector's is someone else's Chrome.
    other = f'--user-data-dir={settings.chrome_detector_profile}-other'
    p = subprocess.Popen([fake_chrome, other, '--disable-gpu'])
    try:
        assert wait_for(lambda: any(other in a for _, a in processes()))
        assert chromes.detector() == []
        assert chromes.close_detector()['was_open'] is False
        assert p.poll() is None
    finally:
        p.terminate()
        p.wait()


def test_no_chrome(settings):
    got = Chromes(settings, chrome='').open()
    assert not got['ok'] and 'not found' in got['error']


def test_normal_profile_tv_always_opens_a_window(settings, fake_chrome, tmp_path):
    from dataclasses import replace
    c = Chromes(replace(settings, chrome_tv_profile=None), chrome=fake_chrome)
    got = c.open()
    assert got['done']['tv'] == 'Opened a TV window in your normal Chrome.'
    c.close_detector()
    # the fake "normal Chrome" has no --user-data-dir; find and end it
    for pid, a in processes():
        if fake_chrome in a and '--user-data-dir' not in a:
            os.kill(pid, signal.SIGTERM)


@pytest.mark.parametrize('args,main,normal', [
    ('/opt/google/chrome/chrome --new-window https://tv.youtube.com/', True, True),
    ('/opt/google/chrome/chrome --user-data-dir=/x --disable-gpu', True, False),
    ('/opt/google/chrome/chrome --type=renderer --user-data-dir=/x', False, False),
    ('/opt/google/chrome/chrome_crashpad_handler --monitor-self --database=/x', False, False),
    ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', True, True),
    ('/usr/bin/vim /opt/google/chrome/chrome', True, False),
])
def test_process_classification(args, main, normal):
    assert is_main_chrome(args) is main
    assert is_normal_profile_chrome(args) is normal


def test_open_dashboard_uses_an_app_window(chromes, fake_chrome):
    chromes.open_dashboard('http://127.0.0.1:1234')
    assert wait_for(lambda: any(fake_chrome in a and '--app=http://127.0.0.1:1234' in a for _, a in processes()))
    for pid, a in processes():
        if fake_chrome in a and '--app=' in a:
            os.kill(pid, signal.SIGTERM)
