"""Opens the TV and detector Chromes and finds them again (like
scripts/launch-chromes-ubuntu.sh, which stays as the fallback).

- TV Chrome: hardware acceleration on; it goes on the TV. Prod uses the normal
  Chrome profile (chrome_tv_profile null), dev its own profile.
- Detector Chrome: its own profile with --disable-gpu (tab capture gives black
  frames otherwise); it stays on the laptop screen.

A Chrome is found by its --user-data-dir. One with its own profile that is
already open isn't launched again: a second launch would only open a window in
the running one, which keeps the flags it started with. The normal profile can't
be told apart from everyday browsing, so the TV in prod always gets a new window.
"""
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

from .settings import Settings

URL = 'https://tv.youtube.com/'
MAC_CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
CLOSE_WAIT_S = 10


def find_chrome() -> str | None:
    for name in ('google-chrome', 'google-chrome-stable'):
        path = shutil.which(name)
        if path:
            return path
    return MAC_CHROME if os.path.exists(MAC_CHROME) else None


def processes() -> list[tuple[int, str]]:
    """(pid, command line) of every process (Linux and macOS ps)."""
    try:
        out = subprocess.run(['ps', '-ww', '-eo', 'pid=,args='], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    procs = []
    for line in out.splitlines():
        pid, _, args = line.strip().partition(' ')
        if pid.isdigit():
            procs.append((int(pid), args.strip()))
    return procs


def has_flag(args: str, flag: str) -> bool:
    return f' {flag} ' in f' {args} '


def is_main_chrome(args: str) -> bool:
    """Chrome's browser process: not one of its helpers (renderer, GPU, crashpad...)."""
    return '--type=' not in args and 'crashpad' not in args


def is_normal_profile_chrome(args: str) -> bool:
    is_chrome = args.split(' ', 1)[0].endswith('/chrome') or args.startswith(MAC_CHROME)
    return is_chrome and '--user-data-dir=' not in args


class Chromes:
    def __init__(self, settings: Settings, chrome: str | None = None, url: str = URL):
        self.s = settings
        self.chrome = chrome if chrome is not None else find_chrome()
        self.url = url
        self.lock = threading.Lock()

    # --- finding them ---

    @staticmethod
    def _with_profile(procs, profile: Path) -> list[tuple[int, str]]:
        return [(pid, a) for pid, a in procs if is_main_chrome(a) and has_flag(a, f'--user-data-dir={profile}')]

    def detector(self, procs=None) -> list[tuple[int, str]]:
        if not self.s.chrome_detector_profile:
            return []
        return self._with_profile(processes() if procs is None else procs, self.s.chrome_detector_profile)

    def tv(self, procs=None) -> list[tuple[int, str]]:
        procs = processes() if procs is None else procs
        if self.s.chrome_tv_profile:
            return self._with_profile(procs, self.s.chrome_tv_profile)
        return [(pid, a) for pid, a in procs if is_main_chrome(a) and is_normal_profile_chrome(a)]

    def info(self) -> dict:
        procs = processes()
        det, tv = self.detector(procs), self.tv(procs)
        return {
            'chrome': self.chrome,
            'tv': {'open': bool(tv), 'own_profile': self.s.chrome_tv_profile is not None},
            'detector': {'open': bool(det),
                         'gpu_off': all(has_flag(a, '--disable-gpu') for _, a in det) if det else None},
        }

    # --- opening and closing ---

    def _launch(self, *args: str):
        proc = subprocess.Popen([self.chrome, *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
        threading.Thread(target=proc.wait, daemon=True).start()   # reap it whenever it exits

    def open(self) -> dict:
        """Open whichever of the two isn't open. Returns what happened to each, in words."""
        if not self.chrome:
            return {'ok': False, 'error': 'Google Chrome was not found. Install it (version 116 or newer).'}
        with self.lock:
            done, warnings = {}, []
            common = ('--no-first-run', '--no-default-browser-check', '--new-window', self.url)

            tv_profile = self.s.chrome_tv_profile
            if tv_profile is None:
                self._launch('--new-window', self.url)
                done['tv'] = 'Opened a TV window in your normal Chrome.'
            elif self.tv():
                done['tv'] = 'The TV Chrome is already open.'
            else:
                self._launch(f'--user-data-dir={tv_profile}', *common)
                done['tv'] = 'Opened the TV Chrome.'

            det = self.detector()
            if det:
                done['detector'] = 'The detector Chrome is already open.'
                if not all(has_flag(a, '--disable-gpu') for _, a in det):
                    warnings.append('The detector Chrome is open without --disable-gpu, so capture gives black '
                                    'frames. Close all its windows and press Open the Chromes again.')
            elif self.s.chrome_detector_profile:
                self._launch(f'--user-data-dir={self.s.chrome_detector_profile}', '--disable-gpu', *common)
                done['detector'] = 'Opened the detector Chrome.'
            return {'ok': True, 'done': done, 'warnings': warnings}

    def open_dashboard(self, url: str) -> None:
        """The dashboard in a Chrome app window (no tabs or address bar), in the normal profile."""
        if self.chrome:
            self._launch(f'--app={url}')
        else:
            import webbrowser
            webbrowser.open(url)

    def close_detector(self) -> dict:
        """Ask the detector Chrome to quit (SIGTERM: Chrome closes cleanly, as from its menu)."""
        with self.lock:
            pids = [pid for pid, _ in self.detector()]
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            deadline = time.monotonic() + CLOSE_WAIT_S
            while pids and self.detector() and time.monotonic() < deadline:
                time.sleep(0.2)
            still = bool(pids) and bool(self.detector())
            return {'closed': bool(pids) and not still, 'was_open': bool(pids), 'still_open': still}
