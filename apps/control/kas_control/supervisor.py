"""Starts, stops and watches the Kid Ad Shield server (apps/server/server.py).

The server writes its output straight into a log file in the data folder
(logs/console-<time>.log) and runs in its own session, so it keeps covering if
the control app quits or crashes. A small state file (control-server.json in
the data folder) remembers which process it is, so the next control app finds
it again ("adopts" it) and can still stop it.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from collections import deque
from datetime import datetime
from pathlib import Path

from .settings import Settings

STATE_FILE = 'control-server.json'
KEEP_LINES = 3000            # raw console lines held in memory for the dashboard
STOP_WAIT_S = 5              # after SIGTERM, before SIGKILL


class StartRefused(Exception):
    pass


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def command_line(pid):
    """The process's command line, or '' if it's gone or unreadable."""
    try:
        r = subprocess.run(['ps', '-ww', '-p', str(pid), '-o', 'command='], capture_output=True, text=True, timeout=2)
        return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def answers_health(url, timeout=0.5):
    try:
        with urllib.request.urlopen(f'{url}/health', timeout=timeout) as r:
            return bool(json.load(r).get('ok'))
    except (OSError, ValueError):
        return False


class Supervisor:
    def __init__(self, settings: Settings, python=sys.executable, inhibit=True):
        self.s = settings
        self.python = python
        self.inhibit = inhibit and shutil.which('gnome-session-inhibit') is not None
        self.state_path = settings.data_dir / STATE_FILE
        self.logs_dir = settings.data_dir / 'logs'
        self.lock = threading.RLock()   # info() is called with it held
        self.lines = deque(maxlen=KEEP_LINES)   # (seq, text)
        self.seq = 0
        self.proc = None          # Popen, when this control app started it
        self.pid = None
        self.log_path = None
        self.log_only = False
        self.started_at = None
        self.exit_code = None     # set when the server stopped without Stop being pressed
        self.stopping = False
        self.generation = 0       # bumps on each start, ending the previous tail thread
        self._adopt()

    # --- what's running ---

    def command(self, log_only):
        cmd = [self.python, '-u', str(self.s.server_script),
               '--port', str(self.s.server_port), '--data-dir', str(self.s.data_dir)]
        if log_only:
            cmd.append('--log-only')
        if self.inhibit:   # keep the screen awake while covering (Ubuntu)
            cmd = ['gnome-session-inhibit', '--inhibit', 'idle', *cmd]
        return cmd

    def _is_ours(self, pid):
        return pid_alive(pid) and str(self.s.server_script) in command_line(pid)

    def alive(self):
        if self.proc is not None:
            return self.proc.poll() is None
        return self.pid is not None and self._is_ours(self.pid)

    def info(self):
        with self.lock:
            running = self.alive()
            return {
                'state': 'running' if running else ('exited' if self.exit_code is not None else 'stopped'),
                'pid': self.pid if running else None,
                'log_only': self.log_only if running else False,
                'started_at': self.started_at if running else None,
                'exit_code': None if running else self.exit_code,
                'log_file': str(self.log_path) if self.log_path else None,
            }

    # --- start / stop ---

    def start(self, log_only=False):
        with self.lock:
            if self.alive():
                raise StartRefused('The server is already running.')
            if answers_health(self.s.server_url):
                raise StartRefused(f'Another server is already answering on port {self.s.server_port} '
                                   '(started from a terminal?). Stop it there first.')
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            now = datetime.now()
            log_path = self.logs_dir / f'console-{now:%Y-%m-%d_%H%M%S}.log'
            with open(log_path, 'ab') as out:
                self.proc = subprocess.Popen(self.command(log_only), stdout=out, stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL, cwd=self.s.root, start_new_session=True)
            self.pid = self.proc.pid
            self.log_path = log_path
            self.log_only = log_only
            self.started_at = now.isoformat(timespec='seconds')
            self.exit_code = None
            self.stopping = False
            self._write_state()
            self._follow()
        return self.info()

    def stop(self):
        with self.lock:
            if not self.alive():
                self._forget()
                return self.info()
            self.stopping = True
            pid = self.pid
        # The server and gnome-session-inhibit share a process group (start_new_session).
        self._signal(pid, signal.SIGTERM)
        deadline = time.monotonic() + STOP_WAIT_S
        while self.alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        if self.alive():
            self._signal(pid, signal.SIGKILL)
            while self.alive():
                time.sleep(0.05)
        with self.lock:
            self._forget()
        return self.info()

    @staticmethod
    def _signal(pid, sig):
        try:
            os.killpg(pid, sig)
        except ProcessLookupError:
            pass

    # --- state file, so a restarted control app finds the server ---

    def _write_state(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'pid': self.pid, 'log_file': str(self.log_path),
                                   'log_only': self.log_only, 'started_at': self.started_at}) + '\n')
        os.replace(tmp, self.state_path)

    def _forget(self):
        self.state_path.unlink(missing_ok=True)

    def _adopt(self):
        try:
            st = json.loads(self.state_path.read_text())
            pid = int(st['pid'])
        except (OSError, ValueError, KeyError, TypeError):
            return
        if not self._is_ours(pid):
            self._forget()
            return
        self.pid = pid
        self.log_path = Path(st['log_file']) if st.get('log_file') else None
        self.log_only = bool(st.get('log_only'))
        self.started_at = st.get('started_at')
        if self.log_path:
            self._follow()

    # --- raw console ---

    def _follow(self):
        """Read the log file as the server writes it. Called with the lock held."""
        self.generation += 1
        self.lines.clear()
        threading.Thread(target=self._tail, args=(self.generation, self.log_path), daemon=True).start()

    def _tail(self, gen, path):
        try:
            f = open(path, encoding='utf-8', errors='replace')
        except OSError:
            return
        partial = ''
        with f:
            while gen == self.generation:
                chunk = f.readline()
                if chunk:
                    partial += chunk
                    if partial.endswith('\n'):
                        self._add(gen, partial.rstrip('\n'))
                        partial = ''
                    continue
                if not self.alive():
                    rest = partial + f.read()
                    for line in rest.splitlines():
                        self._add(gen, line)
                    self._ended(gen)
                    return
                time.sleep(0.2)

    def _add(self, gen, text):
        with self.lock:
            if gen == self.generation:
                self.seq += 1
                self.lines.append((self.seq, text))

    def _ended(self, gen):
        with self.lock:
            if gen != self.generation:
                return
            if not self.stopping:   # it stopped on its own (crash, port taken, killed elsewhere)
                code = self.proc.returncode if self.proc is not None else None
                self.exit_code = code if code is not None else -1
            self._forget()

    def console(self, since=0):
        with self.lock:
            return {'ok': True, 'seq': self.seq,
                    'lines': [{'seq': n, 'text': t} for n, t in self.lines if n > since]}
