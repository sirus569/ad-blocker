"""This copy's settings.json (repo root = dev, installed release = prod)."""
import json
import os
from dataclasses import dataclass
from pathlib import Path

# apps/control/kas_control/settings.py -> the copy's root, three folders up.
ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    env: str
    server_port: int
    control_port: int
    data_dir: Path
    chrome_tv_profile: Path | None = None   # None = the normal Chrome profile
    chrome_detector_profile: Path | None = None
    root: Path = ROOT

    @property
    def server_script(self) -> Path:
        return self.root / 'apps' / 'server' / 'server.py'

    @property
    def server_url(self) -> str:
        return f'http://127.0.0.1:{self.server_port}'

    @property
    def control_url(self) -> str:
        return f'http://127.0.0.1:{self.control_port}'


def _profile(value) -> Path | None:
    return Path(os.path.expanduser(value)) if value else None


def read_settings(root: Path = ROOT) -> Settings:
    with open(root / 'settings.json') as f:
        s = json.load(f)
    return Settings(
        env=s['env'],
        server_port=int(s['server_port']),
        control_port=int(s['control_port']),
        data_dir=(root / os.path.expanduser(s['data_dir'])).resolve(),
        chrome_tv_profile=_profile(s.get('chrome_tv_profile')),
        chrome_detector_profile=_profile(s.get('chrome_detector_profile')),
        root=root,
    )
