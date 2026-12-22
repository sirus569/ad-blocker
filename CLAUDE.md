# Kid Ad Shield: notes for working in this repo

Covers and mutes the TV during commercial breaks in live YouTube TV (and labeled ads on Netflix / Prime Video). What it does and what it relies on: `spec/SPEC.md`. How to run it: `README.md`. Ideas not built yet: `spec/IDEAS.md`.

Layout: one sub-app per folder in `apps/` (`server/`, `extension/`, `control/`), hand-run scripts in `scripts/`, tasks in the root `justfile` (run `just` to list them), the spec in `spec/`, throwaway experiments in `research/`.

## Dev and prod

| Machine | Role | OS |
|---|---|---|
| **Home theater ThinkPad** | **Prod** (the laptop on the TV, over HDMI) **and** sometimes dev | Ubuntu 26.04, GNOME on Wayland |
| **Mac** | Dev only | macOS |

- **The repo is dev. Prod is the installed copy in `~/.local/share/kid-ad-shield/`, created and updated only by `just install` / `just rollback`.** Each copy's root `settings.json` says which it is (dev: server port 8797, data in `<repo>/data/`, dev Chrome profiles; prod: 8787, its own data folder, the real Chromes), so work in the repo never reaches prod, on either machine. Details: SPEC §8 "Prod and dev".
- Getting a change to the TV: merge to `main`, `just release X.Y.Z`, then `just install vX.Y.Z` on the ThinkPad.
- Moving code between machines goes through git (`origin` on GitHub). Commit and push on one machine, pull on the other.

## Rules that don't bend

- **Cover and mute only; when unsure, show the game.** Every failure falls toward not covering. Never seek, skip or change playback speed (SPEC §1, unless an idea in IDEAS.md that changes this has been decided and built).
- **Local only:** the server binds to `127.0.0.1`.
- **`server.py` is Python standard library only.** No packages. (The control app, `apps/control/`, is a separate process with its own dependencies through uv.)
- The extension is plain JavaScript with no build step, loaded unpacked; Chrome 116+.

## Working conventions

- New ideas go into `spec/IDEAS.md` (next free number, status, date added). Build none without the user's go.
- When an idea is built, move what it does into `spec/SPEC.md` and remove it from IDEAS.md. Keep README in step with user-visible changes.
- `just check` before committing: syntax checks, a server smoke test and the control app's tests.
- Testing without a live game: `just server --fake-break START END CHANNEL` (see SPEC §5) and `just server --log-only` run the dev server.
- `just control` runs the dev control app (SPEC §9): dashboard at http://127.0.0.1:8795 with hot reload. It needs uv and Node 24 (through nvm; `scripts/node-env.sh` finds it). Dashboard logic goes in `web/src/logic.ts` with Vitest tests; components only draw.
- `research/` holds throwaway spikes and hardware tests; nothing there is shipped.
