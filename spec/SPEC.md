# Kid Ad Shield: spec

Kid Ad Shield covers the TV and mutes it during commercial breaks in **live YouTube TV** (live sports). It also does this for labeled ads on **Prime Video** and **Netflix**. Everything runs on one laptop (Mac or Ubuntu) connected to a TV over HDMI.

Layout: `apps/server/` holds the server, `apps/extension/` the Chrome extension (Chrome 116+; its `manifest.json` holds the one version number), `apps/control/` the control app with its dashboard (section 9), and `scripts/` the Ubuntu Chrome launcher plus the check, release and install scripts, run through the root `justfile`. `settings.json` at the root says whether a copy is dev or prod (section 8). Ideas for later are in `spec/IDEAS.md`. Experiments are in `research/`.

## 1. Rules

- **Cover and mute only.** Never skip, block, seek past or speed up ads. Never set `video.currentTime` or `playbackRate`, and never call any of the player's seek methods. The player API is used read-only.
- **When unsure, show the game.** Every tunable and every failure fails toward *not covering*. A few seconds of ad showing is acceptable; hiding live play is not.
- **Kill switch: stop `server.py`** (**Stop** in the control app, or Ctrl+C on `just prod-server`). With the server unreachable, nothing covers automatically on any site. Manual cover still works.
- **Local only.** The server binds to `127.0.0.1`. There is no phone remote, no LAN access and no cloud.
- **One channel per session.** If the channel changes, the detector follows it and resets.

## 2. How it works

Two Chrome instances play the same YouTube TV channel. Both load the same extension:

- **Detector Chrome** (separate profile, `--disable-gpu`, lowest quality, muted, on the laptop screen) plays **ahead** of the TV. Its extension, in **reporter** mode, captures its own tab and watches the corner of the picture for the channel logo to disappear. It records each break as a range of **content timestamps** (`ref`).
- **TV Chrome** (normal profile, hardware acceleration on, fullscreen on the TV) is deliberately **behind** live, by pausing about 5 minutes to build a lead. Its extension, in **cover** mode, covers and mutes while the content it shows falls inside a recorded break.
- **`server.py`** stores the breaks and passes them from the detector to the TV.

## 3. What it relies on: YouTube TV

| Attribute | How it's used |
|---|---|
| The player element `.html5-video-player` (or `#movie_player`) exposes YouTube's standard player API (`base.js`). Its methods are attached by the page's own JavaScript, so only a `"world": "MAIN"` script can see them | `page-probe.js` reads them; the isolated `content.js` cannot |
| `player.getMediaReferenceTime()` returns the Unix time (seconds) of the content on screen. It is the same for the same content in any player, whenever that player was loaded, and it follows pauses. At live it reads about 18–20 s behind the wall clock | `ref`: the only timeline used for breaks, lead and cover decisions |
| `video.currentTime` depends on when the player loaded, so two players disagree | Never used for sync |
| `player.isAtLiveHead()` | Warns when the TV is at live (no lead) |
| The channel ID is the `<id>` in `https://tv.youtube.com/watch/<id>` | Keys breaks; the detector navigates there to follow the TV |
| Live broadcast breaks carry no ad label (`ytu-ads-title-tray` stays hidden) | Breaks must be found by video analysis |
| The broadcaster's logo sits in a corner of the picture during play and is gone during commercial breaks | The detection signal |
| With Chrome's GPU **off**, `chrome.tabCapture` returns real frames of the DRM video. With the GPU on they are black. The capture is the whole tab viewport, fitted (centered, uniform scale) inside a stream that may have a different shape. It survives a navigation with a ~0.5 s blank blip, and it ends when the tab closes | Detector runs in the GPU-off Chrome, crops the picture, skips blank frames, and needs Start capture again after the tab is closed |
| YouTube-inserted ads show `ytu-ads-title-tray` with `.ad-sponsored-text` / `.remaining-duration` | Label detection (section 4) |
| The player sometimes un-mutes on its own | Re-mute on `volumechange` while covered |
| The player is replaced on reload (roughly hourly) or a channel change | Re-query the player and video on every tick; a missing player means no reading |

## 4. What it relies on: Netflix and Prime Video (labeled ads)

No detector is used here: the page's own ad label is the signal. It runs only in cover mode, and only while the server is up.

**Netflix** (`*.netflix.com`, ad-supported plan):

| Attribute | How it's used |
|---|---|
| `[data-uia="ads-info-container"]` inside `[data-uia="player"]` holds `ads-info-text` ("Ad"), `ads-info-count` ("1 of 5") and `ads-info-time`. The class names are generated; the `data-uia` names are the stable hooks | Covers while the container is in the page with text, even if it is not yet visible (it fades in over its first ~1 s) |
| The container stays through every ad of a break and is removed ~0.5 s after the break ends | One cover per break; sound returns once the label is gone |
| `ads-info-time` is the time left in the **whole break** (`m:ss`, or seconds only under a minute), and counting stops when the video is paused | Drives the countdown and the planned curtain opening |

The general "Ad…" text scan is off on Netflix, so a title starting with "Ad" never covers. If Netflix renames the label, nothing covers.

**Prime Video** (`*.amazon.com`, `*.primevideo.com`): detection uses the `AD_SELECTORS` list in `content.js` and an "Ad" text scan of the player (matching "Ad", "Ad 0:15", "Ad 1 of 3", but not "Add" or "Adventure"). Prime Video live broadcast breaks are not covered.

## 5. Server (`apps/server/server.py`)

Python standard library only. It uses `ThreadingHTTPServer` on `127.0.0.1`, port `server_port` from the copy's `settings.json` (prod 8787, dev 8797), with one lock around shared state. It has no detector code: it stores data and serves it.

- **Data folder** (`data_dir` in `settings.json`; prod `~/.local/share/kid-ad-shield/data/`, dev `<repo>/data/`): every file the server writes lives here, never in the code folder: the DB, `logs/`, learned logo templates in `templates/`, and the optional `config.json`. A data folder with no `templates/` yet gets a copy of the shipped ones in `apps/server/templates/`; after that, saved templates are never replaced. `trivia.json` and `review.html` ship with the code.
- **Storage:** SQLite `kid-ad-shield.db` (schema and queries in `db.py`), organized as **program → airing → breaks**. A program is the name picked in the detector popup; with none picked it is `channel <id>`. A new airing starts when a program has been quiet for 3 h. An airing's start (program time 0:00:00) is the first detector `ref`, or `--program-start`, and can be edited on the review page. The TV's live list is kept in memory: it is loaded from the last 6 h of breaks at startup. DB errors are logged and ignored by the live path.
- **Status line** every 5 s: `detector ✓ ch=… logo ok  tv ✓ ch=…  lead 4:40  breaks 3 (1 open)`. A side gets `✗` when its heartbeat is older than 3 s, and the detector also gets `✗` when `capture_ok` is false. The line adds `TV AT LIVE (no lead)` and `channel mismatch` when they apply.
- **Display awake:** on Mac it runs `caffeinate -d` as a child process. On Ubuntu, wrap the server in `gnome-session-inhibit`.
- **Flags:**
  - `--port N`, `--data-dir DIR`: override `settings.json` (used by the smoke test in `scripts/check.py`).
  - `--log-only`: store and log breaks, but `/tv/sync` returns none.
  - `--program-start HH:MM[:SS]`
  - `--fake-break START END CHANNEL` (repeatable, for testing). `+N` means N seconds after the TV's first `ref`, `open` is an open end, and `tv` means the TV's channel.
- **Config:** an optional `config.json` in the data folder sets `{"offset_s": {"<channel>": 0.0}}`, which is applied to break times.

### Endpoints

| Endpoint | Purpose |
|---|---|
| `POST /detector/report` `{channel, ref, at_live, paused, wall, capture_ok, logo, program}` | Detector heartbeat, every 500 ms. Response `{ok, follow_channel}`: the TV's channel when it differs from the detector's |
| `POST /detector/break` `{key, channel, start_ref, end_ref\|null}` | Upsert by client `key`: sent once when a break opens and again when it closes. Rejected if `end_ref <= start_ref`. An open break is discarded once the detector is 240 s past its start |
| `GET /tv/sync?channel&ref&at_live&paused` | Returns `{ok, detector_alive, breaks:[{id, start, end\|null, parts}]}` for that channel, ending after `ref - 60` or still open. `detector_alive` means a report within 10 s, with `capture_ok` true, on the same channel |
| `POST /detector/trace` | Per-second logo scores, appended to `logs/trace-<session>.csv` |
| `GET /templates`, `GET /template?name=`, `POST /template {name, template\|null}` | Logo templates per program, kept in `templates/<slug>.json`. The server validates them; `null` deletes |
| `GET /trivia?channel=` | Returns `{question, answer\|null, recent}` from `trivia.json`, which is re-read on every call. Questions are dealt like a shuffled deck per airing, and each one asked is recorded in `trivia_asked`. `recent` lists up to 4 earlier questions. A broken file gives `question: null` |
| `GET /review` + `/api/programs`, `/api/airing`, `/api/airing/start`, `/api/mark`, `/api/merge`, `/api/unmerge` | Review page: programs, airings and breaks in program time. You can mark break edges early or late, merge or unmerge adjacent breaks, and see the trivia asked. Same-origin only. Review edits never change live covering |
| `GET /health` | `{ok: true}` |
| `GET /status` | What the status line shows, as data: `{ok, env, log_only, detector, tv, lead_s, tv_at_live, channel_mismatch, breaks:{total, open}, events_seq}`. `detector` (`ok`, `age_s`, `capture_ok`, `channel`, `program`, `logo`, `at_live`, `paused`) and `tv` (`ok`, `age_s`, `channel`, `at_live`, `paused`, `in_break`) are null until that side reports. `in_break` means the TV's `ref` is inside a (joined) break, not that it is covered. `lead_s` is null unless both sides are `ok` |
| `GET /events?since=N` | `{ok, seq, events}`: events with `seq > N`, in plain words for the control app's log (`break_open`, `break_close`, `break_joined`, `break_discarded`, `break_fake`, `template_saved`, `template_removed`, `db_error`). Each has `seq`, `at`, `level` (`info` / `warning` / `error`), `kind`, `text` and kind-specific fields. In memory only, last 500 |

**Joined breaks:** before sending, the server joins a break that starts no more than `JOIN_GAP_S` = 10 s after the previous one ended. This also covers negative gaps, which come from the detector resetting. The joined break keeps the first part's `id` and `start`, takes the last part's `end`, and lists every part's start in `parts`. Joining happens only in what the server sends; the stored breaks are unchanged. The rules live in `join_reason()`.

**Logs:** `logs/breaks-<session>.log` gets one line per break open or close, in program time and broadcast clock time. Each join is logged too.

## 6. Extension (`apps/extension/`)

One codebase. The popup sets the **mode**, `cover` (the default) or `reporter`, which is stored with `enabled` and `running` in `chrome.storage.local` so each Chrome keeps its own. `message`, `debug` and `countdown` are kept in `storage.sync`. `background.js` does all network I/O, with a 1000 ms timeout, to `http://127.0.0.1:<server_port>` from the extension's own `settings.json` (`host_permissions` is `http://127.0.0.1/*`, any port). If that file can't be read, it makes no requests, which content scripts treat as server down. Unless `env` is `prod`, the toolbar title and popup heading say **Kid Ad Shield (DEV)**.

**Page probe** (`page-probe.js`, MAIN world, YouTube TV only): every 250 ms it reads `getMediaReferenceTime()`, `isAtLiveHead()`, `video.paused`, the video's rect and intrinsic size, the window size and `wall` time. It dispatches these as a `kas-probe` event; a failed call reports `ref: null`. `content.js` treats a probe older than 1 s, or with `ref: null`, as **no reading**.

### Reporter mode (detector Chrome)

- Never covers. Mutes every video on every tick.
- POSTs `/detector/report` every 500 ms, and forwards each probe to the offscreen detector.
- **Start capture:** in the popup on the YouTube TV tab, pick a **Program** (saved ones are listed, or choose "New program…") and press Start capture. The popup gets a `tabCapture` stream ID, and `background.js` opens the offscreen document. The badge shows `OK`, or `CLICK` when capture isn't running.
- `capture_ok` is true only while the track is `live`, a frame arrived in the last 3 s, the probe is fresh, and the report comes from the captured tab.
- On `follow_channel`, it navigates to that channel. This happens at most once per 10 s (tracked in `sessionStorage`), and only for IDs matching `^[\w-]+$`.

### Cover mode (TV Chrome)

- **Start/Stop** in the popup (badge `ON`). While stopped, it sends no requests and does no automatic covering. Stop uncovers immediately.
- Every 500 ms it calls `GET /tv/sync`, or `GET /health` on pages with no probe. **3 failed requests = server down**: it clears the breaks, uncovers, unmutes, and turns off all automatic covering until a request succeeds.
- **Cover decision** every 250 ms, local only. `ref` = the probe's `ref`, plus the time elapsed since the probe if playing. Cover if any of these holds:
  - a confirmed break with `start + START_DELAY <= ref < end - END_EARLY`;
  - an open break with `ref >= start + START_DELAY` and `detector_alive`;
  - an ad label is detected (section 4) and the server is up;
  - manual cover is on (Option/Alt+Shift+K, or the popup's **Cover now**).
- Constants: `START_DELAY = 0`, `END_EARLY = 1.5`, `MAX_COVER_S = 180`. Positive values only shrink the covered span.
- **Max cover:** after 180 s covering one break, uncover and never re-cover it. For a joined break the cap counts per part: it restarts at each later part. Labeled ads have no cap.
- **Uncover now** (popup): turns manual cover off, skips the current break (all its parts), and dismisses a labeled ad until its label goes.
- **Muting:** only videos the extension muted are unmuted. While covered, any un-mute is reverted at once.
- Option/Alt+Shift+D and `kidAdShieldDump()` print a state dump.

### The overlay

- **Curtains:** two halves close over `CURTAIN_S` = 5 s. When the cover's end is known (the break's end, the cap, or Netflix's timer), opening starts 5 s early, so the picture is fully back exactly at the uncover moment, and sound returns then. Unplanned uncovers open in 0.6 s.
- **Countdown scenes:** each cover shows one scene: `moon`, `ring`, `chicken`, `pool` or `diaper`. The scene is either pinned in the popup or random, never the same as the last one. The time left is `min(end - END_EARLY - ref, MAX_COVER_S - covered)`, shown as `m:ss`. Progress runs over a span fixed when the end first becomes known, and it holds while paused. When the end is unknown, the scene shows "Back soon". Manual and label covers without a time show no countdown. `prefers-reduced-motion` stops the animations.
- **Trivia:** a question from `/trivia`. The answer appears after 15 s, and a new question comes every 21 s (30 s for open-ended questions, which say "No right answer. Talk it over!"). Up to 4 earlier questions are shown as recap cards. Content is laid out from the top so none of these pieces overlap.
- **Message:** the popup's message, shown on the cover.

## 7. Detector (`offscreen.js`, reporter mode)

Runs in an offscreen document fed by `chrome.tabCapture`, using plain canvas math. Frames never leave the extension.

- **Frames:** at 4 fps, it crops the **picture** out of the captured tab and downscales it to 480 px wide. The picture is the video's rect shrunk to its intrinsic aspect ratio (`object-fit: contain`), then mapped from page px to stream px with one uniform scale `k = min(streamW/innerW, streamH/innerH)` plus the centering offset, and inset by 1%. This is recomputed every frame.
- **Time:** a frame's `ref` = `probe.ref + (now - probe.wall)`, or `probe.ref` if paused. Frames are skipped when the probe is older than 2 s, when `ref` is null, or when the frame is blank (brightness `sd < 2`). A blank frame never counts as "logo absent".
- **Learning the logo:** it looks at the four corners, each 25% × 25%. It computes a Sobel edge map (threshold `EDGE_THR` = 24) and runs over 90 s of content. Pixels that are edges in ≥ 85% of frames, and at least 3 px from the picture's border, form the mask. The corner with the best mask wins. Fewer than 60 pixels means `logo: none`, and that channel is not detected.
- **Templates:** the mask is saved on the server under the program name. A known program loads it instantly. If the server can't be reached, the detector neither learns nor detects (`logo: none`) and retries every 5 s. **Relearn** on the debug page starts over.
- **Score:** the fraction of mask pixels that are edges in the current frame. It takes the median per 1 s of `ref`, and the logo counts as present when the score ≥ 0.5 × the learned baseline.
- **Breaks:** a break opens after the logo has been absent for **15 s** (start = the first absent second) and closes after it has been present for **3 s** (end = the first present second). Shorter absences (replays, graphics) are ignored. The open break is sent immediately, and sent again when it closes. A `ref` jump of more than 5 s, or a gap of more than 2 s in the frames, resets the current segment. If the server is unreachable, the break is dropped.
- **Debug page:** shows the cropped frame with the mask overlay, the crop geometry, the live score and threshold, recent breaks, and Relearn.

**Saved logo templates:** ABC MNF, CBS Football, ESPN, Fox, NBC SNF, NBC – WNBA, USA WNBA.

## 8. Setup

- Laptop lid **open** (clamshell mode would move the detector onto the TV). TV Chrome fullscreen on the TV. Detector Chrome windowed on the laptop screen, never minimized, quality lowest. YouTube TV uses 2 streams.
- After launching the detector Chrome: open the popup on the YouTube TV tab, pick the program, and press **Start capture**. In the TV Chrome: press **Start**, then pause ~5 min to build the lead. Don't jump to live.

| | Mac | Ubuntu |
|---|---|---|
| Chromes | TV: normally. Detector: `open -na "Google Chrome" --args --user-data-dir="$HOME/.chrome-detector" --disable-gpu` | `just prod-chromes` |
| Server | `just prod-server` | `just prod-server` (runs it under `gnome-session-inhibit`) |
| Two displays | "Displays have separate Spaces" **on** | Nothing to set |

`launch-chromes-ubuntu.sh` starts both Chromes on `tv.youtube.com`, detached, with the profiles named in its copy's `settings.json` (`chrome_tv_profile` null = the normal profile). It warns if the detector-profile Chrome is already running without `--disable-gpu`, and if nothing is listening on the server port. It doesn't start the server or place windows.

### Prod and dev

The TV always runs an installed release (prod); the git checkout is dev. Each copy has `settings.json` at its root, read by the server, the launcher and (its own copy in `apps/extension/`) the extension. Nothing else tells them apart: no flags, no machine checks.

| `settings.json` | Prod (written by install) | Dev (committed in the repo) |
|---|---|---|
| `env` | `prod` | `dev` |
| `server_port` | 8787 | 8797 |
| `control_port` | 8786 | 8796 |
| `data_dir` | `~/.local/share/kid-ad-shield/data` | `data` (relative to the repo) |
| `chrome_tv_profile` | null (the normal profile) | `~/.chrome-dev-tv` |
| `chrome_detector_profile` | `~/.chrome-detector` | `~/.chrome-dev-detector` |

Prod lives outside the repo, so nothing done in the repo (edits, `git clean`, searches, worktrees) can reach it:

```
~/.local/share/kid-ad-shield/
  releases/<version>/   a release tag's files, with the prod settings written in
  current               link to the release in use; prod runs from here
  extension/            copy of the current release's extension (Load unpacked from here)
  data/                 prod data; only the prod server writes it
  installs.log          one line per install or rollback
```

- **`just check`** (`scripts/check.py`): Python and shell syntax, JSON files parse, the two `settings.json` files agree, extension JavaScript with `node --check` when Node is installed, and a smoke test that starts the server on a free port with a temporary data folder and checks `/health`, the seeded templates, `/status` and `/events`; then the control app's tests (`apps/control/`, pytest through `uv run --frozen`, skipped without uv), and the dashboard's typecheck, Vitest tests and build into a temporary folder (skipped without Node or before `npm ci`).
- **`just release X.Y.Z`** (`scripts/release.py`, either laptop): refuses unless on a clean `main` with a new tag and passing checks; sets the version in `manifest.json`, commits `Release X.Y.Z`, tags `vX.Y.Z` and pushes `main` and the tag (`--no-push` to skip).
- **`just install vX.Y.Z`** (`scripts/install.py`, the home theater laptop): fetches tags, unpacks the tag with `git archive` next to the releases, refuses if its manifest version differs from the tag, writes the prod `settings.json` files, builds the control app's dashboard (`npm ci`, `npm run build`; Node from PATH or nvm), runs the tag's own `check.py`, removes `node_modules`, then moves it into `releases/`, makes the control app's virtualenv there (`uv sync --frozen --no-dev`: a virtualenv can't be moved), switches `current` (an atomic link swap) and replaces `extension/`. On Linux it writes `~/.local/share/applications/kid-ad-shield.desktop` (Exec `current/apps/control/.venv/bin/kas-control --open`), and removes it when the release in use has no control app (rollback does the same). The extension gets a plain folder of its own, not a path through the link, so Chrome's Reload always loads the release in use. Keeps the 3 most recently used releases. Refuses while anything answers on port 8787, so a game never runs on half-changed files. A prod control app (8786) with the server stopped is asked to quit (`POST /api/quit`) first.
- **`just rollback [VERSION]`**: the same switch back to the previous (or a given) release on disk. **`just releases`** lists them and the history.
- **`install.py import-data DIR`**: one time, copies an old data folder (DB through SQLite's backup API, `logs/`, `templates/`, `config.json`) into an empty prod data folder.
- After an install or rollback, each prod Chrome needs **Reload** in `chrome://extensions`.

## 9. Control app (`apps/control/`)

One icon starts everything and one screen shows whether it works, so nobody needs a terminal. Ubuntu prod gets the icon; on the Mac the control app runs only for development (`just control`). The command lines (section 8) keep working without it.

- **Two parts.** A **FastAPI** backend in `kas_control/` (Python, dependencies through **uv**: `pyproject.toml`, `uv.lock`) and a **React + TypeScript** dashboard built with **Vite** in `web/` (Node 24). The backend serves the built dashboard (`web/dist/`) and its own `/api`. Port `control_port` from `settings.json` (prod 8786, dev 8796), on `127.0.0.1`. In dev, Vite's server runs on `control_port - 1` (8795) with hot reload and passes `/api` on to the backend.
- **A separate process from the server.** `server.py` stays standard library only, so the control app's dependencies can't take down covering. The backend reads the server's `GET /status`, `GET /events` and `GET /template` itself and passes them on, so the dashboard talks only to its own origin (no CORS on the server).
- **Running the server** (`supervisor.py`): `python -u server.py --port … --data-dir … [--log-only]`, under `gnome-session-inhibit --inhibit idle` when that exists (display awake), in its own session, with its output written straight into the data folder's `logs/console-<time>.log`. So the server keeps covering if the control app quits or crashes. `control-server.json` in the data folder records the pid, start time and log file; a new control app checks the pid's command line and takes the server over. A server it didn't start (from a terminal) shows as **external**: Start refuses and Stop can't reach it. Stop sends SIGTERM to the server's process group, then SIGKILL after 5 s.
- **Chromes** (`chromes.py`): **Open the Chromes** uses the profiles from `settings.json` and the flags of `launch-chromes-ubuntu.sh`, and finds each Chrome by its `--user-data-dir`. A Chrome with its own profile that's already open isn't opened again; the prod TV Chrome (normal profile) always gets a new window. It warns when the detector Chrome runs without `--disable-gpu`. **Stop** stops the server first (the TV uncovers), then asks the detector Chrome to quit (SIGTERM, a clean close, waiting up to 10 s). The TV Chrome is never closed.
- **The icon** (Linux, written by install: `kid-ad-shield.desktop`, `apps/control/icon.svg`) runs `kas-control --open`: it starts the control app if it isn't running and opens the dashboard in a Chrome `--app` window (no tabs or address bar). If it's already running, it opens another window. **Closing the window leaves everything running** until Stop. **Quit the control app** (under Advanced) works only with the server stopped.
- **Safety.** Every POST accepts only same-origin JSON (`Origin` absent or the control app's own, `Content-Type: application/json`), so a web page can't start or stop anything.

**Dashboard** (what it concludes lives in `web/src/logic.ts`, with Vitest tests; it polls every second):
- **Server:** Running (or log-only) / Stopped / Stopped unexpectedly / Running outside the control app, **Start**, big red **Stop**, **Open the Chromes** with a line per Chrome. **Advanced:** a one-off log-only tick for the next Start, the port, pid and log file, and Quit.
- **Lead:** large "4:32 ahead": green from 3:00, amber from 1:00, red below that (or at live, or with the channels different), with what to do.
- **Detector card:** connection (Connected, Slow after 3 s, Lost after 10 s), capture, channel, program, logo (Learning / Found / None), and the **logo picture**: the frame with the logo's corner outlined, and that corner enlarged with the watched pixels in white, from the program's saved template. It fetches again when the program or the logo state changes.
- **TV card:** connection, channel, playing / paused / in a break, and the at-live and channel-mismatch warnings.
- **Checklist:** the steps of README "Easy start", ticked as the server confirms them, with the hint for the first one not done. **Start capture** (detector popup) and **Start** (TV popup) stay manual: Chrome allows tab capture only after a real click on the extension.
- **Log:** *Pretty* (the server's events in plain words, warnings and errors coloured) and *Raw* (everything the server prints, with a tick to hide the 5 s status line). A new server session starts both over.

**Endpoints** (`kas_control/app.py`): `GET /api/state` (`{ok, env, server_port, server, status, chromes}`: the supervisor's view, the server's `/status` or null, which Chromes are open), `GET /api/events?since=`, `GET /api/console?since=` (raw lines), `GET /api/template?name=`, `POST /api/server/start {log_only}`, `POST /api/server/stop` (also closes the detector Chrome), `POST /api/chromes/open`, `POST /api/quit`.

**Limits:** on Wayland (Ubuntu's default) the app can't place windows, so the TV window is still dragged to the TV. Later, if wanted: a first-time setup screen (Chrome 116+ found, extension path, detector profile).

## 10. Failure behavior

| Failure | Behavior |
|---|---|
| `server.py` stopped | TV uncovers within ~1.5 s; only manual cover works |
| Detector stalled, closed, or capture stopped (`capture_ok: false`) | Confirmed breaks still cover; open breaks uncover; `detector ✗` |
| Detector tab closed | Track ends, badge `CLICK`; press Start capture to resume |
| No `ref` on the TV (player missing or reloading) | No break-based covering until a reading returns |
| Logo not learned (`learning` / `none`) | No breaks for that channel |
| Break POST fails | Break dropped |
| Cover reaches 180 s | Uncover; that break (or part) is never re-covered |
| TV catches up to the detector (small lead) | The open-break rule covers late; expect a few seconds of leak |
| TV at live | Status line warns; detection can't run ahead, so breaks leak |
| Netflix renames its label | Nothing covers |
| Extension reloaded | Content script orphaned; reload the tab |
| Extension `settings.json` unreadable | No server requests: treated as server down, nothing covers automatically |
| Control app quits or crashes | The server keeps running and covering; open the icon again and it finds the server (`control-server.json`) |
| Dev extension in a prod Chrome | It talks to the dev port (8797): no covering; the popup says **(DEV)** |

## 11. Non-goals

Skipping or seeking ads, phone remote, LAN or cloud access, Prime Video live broadcast breaks, audio-based detection.
