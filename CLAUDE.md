# Kid Ad Shield: notes for working in this repo

Covers and mutes the TV during commercial breaks in live YouTube TV (and labeled ads on Netflix / Prime Video). What it does and what it relies on: `spec/SPEC.md`. How to run it: `README.md`. Ideas not built yet: `spec/IDEAS.md`.

Layout: one sub-app per folder in `apps/` (`server/`, `extension/`), hand-run scripts in `scripts/`, the spec in `spec/`, throwaway experiments in `research/`.

## Machines: dev vs prod

| Machine | Role | OS |
|---|---|---|
| **Home theater ThinkPad** (`hostname` = `hometheater-thinkpad`) | **Prod** (the laptop on the TV, HDMI) **and** sometimes dev | Ubuntu 26.04, GNOME on Wayland |
| **Mac** | Dev only | macOS |

- Development happens on **either** machine; prod is **only** the ThinkPad. Run `hostname` before anything that starts, stops or restarts processes.
- **On the ThinkPad, assume a game may be on.** Without the user's go, do not stop or restart a `server.py` on port 8787, kill Chrome processes, touch the detector profile (`~/.chrome-detector`) or the user's normal Chrome profile, or change the prod data (`kid-ad-shield.db`, `logs/`, `templates/`). Check first: `curl -s 127.0.0.1:8787/health` answering means the prod server is up.
- **Today there is no separate prod install:** the ThinkPad runs straight from this checkout (`apps/`). The extension is loaded unpacked from `apps/extension/`, and the server writes its DB, logs and learned logo templates into `apps/server/`. So on the ThinkPad, an edit to `apps/` goes live at the next extension reload or server restart. Keep `main` working; do unfinished work on a branch. A dev/prod split that fixes this is planned: `spec/IDEAS.md` #8.
- Moving code between machines goes through git (`origin` on GitHub). Commit and push on one machine, pull on the other.

## Rules that don't bend

- **Cover and mute only; when unsure, show the game.** Every failure falls toward not covering. Never seek, skip or change playback speed (SPEC §1, unless an idea in IDEAS.md that changes this has been decided and built).
- **Local only:** the server binds to `127.0.0.1`.
- **`server.py` is Python standard library only.** No packages.
- The extension is plain JavaScript with no build step, loaded unpacked; Chrome 116+.

## Working conventions

- New ideas go into `spec/IDEAS.md` (next free number, status, date added). Build none without the user's go.
- When an idea is built, move what it does into `spec/SPEC.md` and remove it from IDEAS.md. Keep README in step with user-visible changes.
- Testing without a live game: `server.py --fake-break START END CHANNEL` (see SPEC §5) and `--log-only`. On the ThinkPad, experiment on a scratch copy of the server folder so the prod DB is never touched, and only while the prod server is stopped: the copy still takes port 8787, which the TV Chrome's extension talks to.
- `research/` holds throwaway spikes and hardware tests; nothing there is shipped.
