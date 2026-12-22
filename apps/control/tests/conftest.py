import socket
import time

import pytest

from kas_control.settings import ROOT, Settings


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


@pytest.fixture
def settings(tmp_path):
    """This copy's real server.py, on free ports, with a throwaway data folder."""
    return Settings(env='test', server_port=free_port(), control_port=free_port(),
                    data_dir=tmp_path / 'data', root=ROOT,
                    chrome_tv_profile=tmp_path / 'tv-profile', chrome_detector_profile=tmp_path / 'det-profile')


FAKE_CHROME = '''#!/usr/bin/env python3
# Stands in for Chrome in tests: runs until SIGTERM, like Chrome's browser process.
import signal, sys, time
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
while True:
    time.sleep(0.1)
'''


@pytest.fixture
def fake_chrome(tmp_path):
    path = tmp_path / 'fake-chrome'
    path.write_text(FAKE_CHROME)
    path.chmod(0o755)
    return str(path)


def wait_for(cond, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.05)
    return False
