# Kid Ad Shield: notes for working in this repo

Covers and mutes the TV during commercial breaks in live YouTube TV (and labeled ads on Netflix / Prime Video). What it does and what it relies on: `spec/SPEC.md`. How to run it: `README.md`. Ideas not built yet: `spec/IDEAS.md`.

Layout: one sub-app per folder in `apps/` (`server/`, `extension/`), hand-run scripts in `scripts/`, the spec in `spec/`, throwaway experiments in `research/`.

## Machines: dev vs prod

| Machine | Role | OS |
|---|---|---|
| **Home theater ThinkPad** | **Prod** (the laptop on the TV, over HDMI) **and** sometimes dev | Ubuntu 26.04, GNOME on Wayland |
| **Mac** | Dev only | macOS |

- **The repo is dev; prod is an installed copy** (planned, `spec/IDEAS.md` #8). Once that is in place, prod lives in `~/.local/share/kid-ad-shield/`, outside the repo, and is created and updated only by `install`. Each copy reads its own config (dev: ports 8797/8796, `<repo>/data/`, dev Chrome profiles; prod: port 8787, its own data folder), so work in the repo never reaches prod, on either machine.
- **Until that cutover (#8 step 5), prod still runs from this checkout on the ThinkPad.** The extension is loaded unpacked from `apps/extension/`, and the server (port 8787) writes its DB, logs and learned logo templates into `apps/server/`. So for now, on the ThinkPad: an edit to `apps/` goes live at the next extension reload or server restart, so keep `main` working and do unfinished work on a branch; and assume a game may be on. Don't stop or restart a server on 8787 (`curl -s 127.0.0.1:8787/health` answers when it's up), kill Chrome, or change the files in `apps/server/` that the server writes, without the user's go. Delete this bullet at cutover.
- Moving code between machines goes through git (`origin` on GitHub). Commit and push on one machine, pull on the other.

## Rules that don't bend

- **Cover and mute only; when unsure, show the game.** Every failure falls toward not covering. Never seek, skip or change playback speed (SPEC §1, unless an idea in IDEAS.md that changes this has been decided and built).
- **Local only:** the server binds to `127.0.0.1`.
- **`server.py` is Python standard library only.** No packages.
- The extension is plain JavaScript with no build step, loaded unpacked; Chrome 116+.

## Working conventions

- New ideas go into `spec/IDEAS.md` (next free number, status, date added). Build none without the user's go.
- When an idea is built, move what it does into `spec/SPEC.md` and remove it from IDEAS.md. Keep README in step with user-visible changes.
- Testing without a live game: `server.py --fake-break START END CHANNEL` (see SPEC §5) and `--log-only`. Until the cutover, on the ThinkPad, test on a scratch copy of the server folder (so the prod DB isn't touched) and only while the prod server is stopped: the copy still takes port 8787.
- `research/` holds throwaway spikes and hardware tests; nothing there is shipped.
