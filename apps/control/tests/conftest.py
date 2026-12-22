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
                    data_dir=tmp_path / 'data', root=ROOT)


def wait_for(cond, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.05)
    return False
