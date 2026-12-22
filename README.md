# Kid Ad Shield

Covers the TV and mutes it during commercials in live YouTube TV (and labeled ads on Prime Video and Netflix). Never skips ads. When unsure, it shows the game.

## How it works

- **Detector Chrome** (laptop screen, muted, ~5 min ahead) watches its own video for the channel logo to disappear and logs each break by content timestamp (YouTube's player reports the same timestamp for the same moment in any window). The detector runs inside the extension, using tab capture; no screen recording.
- **TV Chrome** (on the TV, behind) covers and mutes when the content it's showing falls inside a logged break.
- **`server.py`** connects the two: it stores the breaks and tells each side what it needs. Stop it and the TV uncovers and does nothing.
- **The control app** (the **Kid Ad Shield** icon on Ubuntu) starts and stops the server, opens both Chromes, and shows on one screen whether everything is working. Everything it does can also be done from a terminal (see [Advanced: from a terminal](#advanced-from-a-terminal)).

## Easy start

After the [one-time setup](#one-time-setup), on the home theater laptop (Ubuntu):

1. Laptop lid **open**, TV connected.
2. Click the **Kid Ad Shield** icon in the app grid. The dashboard opens in its own window.
3. Press **Start**, then **Open the Chromes**.
4. Follow the **Getting ready** checklist on the dashboard. It ticks each step as it sees it happen and shows what to do next:
   - In the **detector Chrome** (laptop screen): tune to the channel, set quality to the lowest, keep the window visible. Open the extension popup, pick the **Program** (**New program…** the first time, e.g. `NBC SNF`), and press **Start capture**.
   - Wait for **Logo found** (instant for a program you've watched before, about 90 s of normal play for a new one). The Detector card then shows the logo it learned, so you can see it picked the right thing.
   - Drag the **TV Chrome** window to the TV, tune to the same channel, open the extension popup and press **Start**. Fullscreen, **pause about 5 min** to build the lead, then play. Don't press "Live".
5. The **Lead** panel turns green at 3:00 ahead. Change channels on the TV only; the detector follows.

**Stop** is the kill switch: the TV uncovers at once and the detector Chrome closes. Closing the dashboard window does **not** stop anything; click the icon again to get it back. The **Log** shows each commercial in plain words (**Raw** shows everything the server prints). Log-only mode (detect without covering) and **Quit the control app** are under **Advanced**.

## Project layout

```
apps/                   one folder per app, each runs on its own
  server/               server.py, db.py, review.html, trivia.json,
                        templates/ (the logo templates a new data folder starts with)
  extension/            the Chrome extension, with its own settings.json
  control/              the control app: kas_control/ (FastAPI backend, uv),
                        web/ (React + TypeScript dashboard, Vite), icon.svg
scripts/                things you run by hand (also through `just`)
  launch-chromes-ubuntu.sh   starts the TV and detector Chromes on Ubuntu
  check.py              syntax checks and a server smoke test
  release.py            tags a release
  install.py            installs a release as prod; rollback, list, import-data
settings.json           dev settings: ports, data folder, Chrome profiles
justfile                the tasks: run `just` to list them
data/                   dev data (DB, logs, learned logos), not in git
spec/                   the plan
  SPEC.md               what the product does and what it relies on
  IDEAS.md              running list of ideas to build later
research/               tests and experiments, not needed to run
  spikes/               throwaway tabCapture test extensions (early feasibility tests)
  hardware/             hw-check.sh and load-test.py for Ubuntu laptops, results/ = their output
```

Commands below are run from the project folder.

## Prod and dev

The TV always runs an **installed release** (prod), never the code you're editing (dev). Each copy has a `settings.json` at its root that says which it is; the server, the Chrome launcher and the extension all read it.

| | Prod | Dev |
|---|---|---|
| What | A release tag, installed by `just install` | This git checkout |
| Where | `~/.local/share/kid-ad-shield/` (`current/` = the release in use, `extension/`, `data/`) | The repo |
| Server port | 8787 | 8797 |
| Control app port | 8786 | 8796 |
| Data (DB, logs, learned logos) | `~/.local/share/kid-ad-shield/data/` | `data/` in the repo |
| Chrome profiles | TV: your normal profile. Detector: `~/.chrome-detector` | `~/.chrome-dev-tv`, `~/.chrome-dev-detector` |
| Extension | Loaded from `~/.local/share/kid-ad-shield/extension/` | Loaded from `apps/extension/`; its popup says **Kid Ad Shield (DEV)** |

Dev never reaches prod: other ports, other data, other Chrome profiles, so you can work on the home theater laptop while a game is on. Only `just install` and `just rollback` change prod. Both refuse while the prod server is running; a prod control app with the server stopped is closed for them (open it again from its icon).

**Tools:** Python 3, git, Chrome 116+, and [`just`](https://just.systems). Install `just` with `uv tool install rust-just` (after `curl -LsSf https://astral.sh/uv/install.sh | sh`), `sudo apt install just` on Ubuntu, or `brew install just` on Mac. [uv](https://docs.astral.sh/uv/) also runs the control app (`apps/control/`) and its tests. Node 24 (e.g. `nvm install 24`) builds its dashboard and lets `just check` also check the extension's JavaScript. `just install` needs both on the home theater laptop.

### Releasing and installing

1. Work on a branch; `just check` runs syntax checks, a server smoke test and the control app's tests. Merge into `main`.
2. `just release 2.3.0` (on either laptop, from a clean `main`): checks, bumps the version in `apps/extension/manifest.json`, tags `v2.3.0` and pushes.
3. On the home theater laptop, with the prod server stopped: `git pull`, then `just install v2.3.0`. It unpacks the tag into `~/.local/share/kid-ad-shield/releases/2.3.0/`, writes the prod settings, builds the control app's dashboard, runs the checks again, sets up the control app's Python environment, and switches `current`. On Ubuntu it also adds **Kid Ad Shield** to the app grid (`~/.local/share/applications/kid-ad-shield.desktop`): it opens the dashboard, starting the control app if needed (`just prod-control` does the same). From the Mac: `ssh <home theater laptop> 'cd <repo> && just install v2.3.0'`.
4. In **both** prod Chromes: `chrome://extensions` → Kid Ad Shield → **Reload**.

`just releases` lists what's installed; `just rollback` goes back to the previous release (`just rollback 2.2.0` to a given one). The last 3 releases stay on disk. Prod data is never touched by an install.

### Working in dev

- `just server` runs the dev server (flags pass through: `just server --log-only`, `just server --fake-break +30 +90 tv`).
- `just control` runs the dev control app: open **http://127.0.0.1:8795**, the dashboard (server Start / Stop, Open the Chromes, detector and TV cards, lead, checklist, Pretty and Raw logs) with hot reload. Its Stop also closes the dev detector Chrome (`apps/control/web/`, Vite + React + TypeScript). Its backend is on 8796 (`/api/state`, `/api/events`, `/api/console`, `/api/template`) and also serves the last `npm run build`. The first run does `npm ci`; Node comes from PATH or nvm.
- `just chromes` opens the dev TV and detector Chromes in their own profiles. The first time, sign into YouTube TV in each and load the extension from `apps/extension/` (see [One-time setup](#one-time-setup)).
- Dev review page: http://127.0.0.1:8797/review.

## Mac and Ubuntu

Works on both; the server needs only Python 3 and the extension needs Chrome 116+. What differs:

| | Mac | Ubuntu |
|---|---|---|
| Start both Chromes | TV Chrome: open it normally. Detector: `open -na "Google Chrome" --args --user-data-dir="$HOME/.chrome-detector" --disable-gpu` | `just prod-chromes` (opens both on tv.youtube.com; by hand, the detector is `google-chrome --user-data-dir="$HOME/.chrome-detector" --disable-gpu &`) |
| Start the server | `just prod-server` | `just prod-server` |
| Keep the display awake | Automatic: `server.py` runs `caffeinate` | `just prod-server` runs the server under `gnome-session-inhibit`, which stops the screen from blanking. Or: Settings → Power → Screen Blank → **Never** |
| Two displays | System Settings → Desktop & Dock → "Displays have separate Spaces" **on** | Nothing to set |
| Shortcuts | Option+Shift+K / Option+Shift+D | Alt+Shift+K / Alt+Shift+D |
| Lid | Keep it **open** (clamshell mode moves the detector onto the TV) | Keep it **open** |

Elsewhere in this README, "Option" means Alt on Ubuntu.

## One-time setup

1. **Install prod:** `just install v<latest>` (see [Releasing and installing](#releasing-and-installing); `git tag` lists the releases). It needs uv and Node 24 (see **Tools** above) and adds the **Kid Ad Shield** icon to the app grid. The server itself needs only Python 3 (no packages).
2. **Detector Chrome profile:** start it with **Open the Chromes** on the dashboard, or the command for your system in [Mac and Ubuntu](#mac-and-ubuntu). Sign into YouTube TV in it (skip Chrome sync).
   - **Make it look different:** in the detector Chrome only, open `chrome://settings/manageProfile`, name it **DETECTOR – GPU off** and pick a loud theme color (e.g. red). It stays with that profile, so the TV Chrome keeps the normal look. Tab capture records only the page, not Chrome's toolbar, so this doesn't affect detection.
   - **Check the GPU is off:** open `chrome://gpu` in each Chrome. Detector = "Software only, hardware acceleration unavailable"; TV = "Hardware accelerated". If the detector shows hardware accelerated, it was already running without `--disable-gpu`: quit all its windows and start it again.
3. **Load the extension in both Chromes:** `chrome://extensions` → Developer mode → Load unpacked → `~/.local/share/kid-ad-shield/extension/` (press Ctrl+H in the folder picker to see hidden folders). Pin it. Needs Chrome 116 or newer. For dev Chromes, load `apps/extension/` from the repo instead.
4. **Set modes in the extension popup:** TV Chrome = **Cover**, detector Chrome = **Reporter**.
5. **macOS only:** System Settings → Desktop & Dock → "Displays have separate Spaces" **on**.

## Advanced: from a terminal

Everything the control app does, by hand. Use this on the Mac, or when the control app isn't there. Don't mix the two: a server started here shows on the dashboard as **Running outside the control app**, and only Ctrl+C here stops it.

### Each time

1. Laptop lid **open**, TV connected.
2. `just prod-server` (it also keeps the display awake).
3. Open detector Chrome (command in [Mac and Ubuntu](#mac-and-ubuntu); on Ubuntu `just prod-chromes` opens it and the TV Chrome together) on the laptop screen. Tune to the channel, set quality to the lowest, keep the window visible (never minimized).
4. In the detector Chrome (mode = Reporter), with the YouTube TV tab open and in front, open the extension popup, pick the **Program** from the dropdown (programs you've watched before are listed; choose **New program…** and type a name like `NBC SNF` the first time), then press **Start capture** (the button hides while capture is running and comes back if it stops; pressing it never relearns the logo). A program you've watched before loads its saved logo instantly; a new one learns it in the first ~90 s of normal play. The toolbar badge shows OK when frames are flowing (CLICK means capture isn't running). Redo this if you close the tab.
5. TV Chrome on the TV: same channel. Open the extension popup and press **Start** (the badge shows ON; until then the TV Chrome never contacts the server). Fullscreen, **pause ~5 min** to build the lead, then play. Don't hit "Live".
6. Check the server's status line: `detector ✓  tv ✓  lead 4:xx`.

Change channels on the TV only; the detector follows.

## Controls

- **Kill switch:** **Stop** on the dashboard, or Ctrl+C on the server (`just prod-server`). TV uncovers within ~2 s.
- **Start / Stop (TV Chrome popup):** Stop uncovers at once and stops all server contact; Start resumes. It remembers the choice across restarts.
- **Manual cover:** popup buttons **Cover now** / **Uncover now** (TV Chrome), or click the video and press Option+Shift+K. Both work without the server. The shortcut only works when the TV page has keyboard focus, so the buttons are more reliable. **Uncover now** during a detected break dismisses that break for good; during a labeled ad it stays off until that ad's label goes away. In fullscreen, move the mouse to the top of the TV screen to reach the toolbar.
- **Diagnostics:** Option+Shift+D prints ad-looking page elements to the console.
- **Detector debug page:** open from the detector Chrome's popup. Shows the crop, the learned logo mask, the live score, and a **Relearn** button.

## Overlay and trivia

- The cover closes like a curtain over 5 s and opens again so the game is fully back exactly when the break ends (it starts opening 5 s early; the sound comes back at the end). If something goes wrong (server stopped, Stop, Uncover now) it opens in under a second.
- **Countdown:** each cover shows one of five, a different one each break (never the same twice in a row), or the one picked under **Countdown on the cover** in the TV Chrome popup:
  - **Moon:** wanes from full to nothing, time in its middle.
  - **Ring:** drains clockwise from 12 o'clock around the time.
  - **Chicken crossing the road:** walks from the curb to its coop on the far side ("Why did the chicken cross the road?" ... "To get to the other side!").
  - **Filling the pool:** a tap fills the pool and a rubber duck rides the water up.
  - **Diaper change:** stinky diaper, wipes, powder puff, then a clean, happy baby, a quarter of the time each.

  The picture scenes show the time (**m:ss**) beside them. With no time to count (manual cover, Prime Video labels, or a break whose end isn't known yet) the scene waits: half moon, full breathing ring, chicken tapping its foot at the curb, tap dripping into the empty pool, baby kicking in a clean diaper; break covers add **Back soon**.
- While covered it shows trivia from **`trivia.json`** (in `apps/server/`, shipped with each release): a question, then the answer 15 s later, a new one 6 s after that (21 s a round; 30 s for questions with no right answer, so there's time to talk them over). Questions don't repeat within a game until all of them have been asked, and the last 4 from this game (with answers) sit as cards along the bottom of the cover. Edit it in the repo; it reaches the TV with the next release (`just release`, then `just install`). Format: `[{"q": "Question?", "a": "Answer"}, {"q": "Open-ended question?"}]` (leave out `"a"` for questions with no right answer).

## Netflix

Netflix shows its own ad label ("Ad 1 of 5 · 2:01", top right), so it needs only the TV Chrome and `server.py`: no detector Chrome, no lead, no logo.

1. `just prod-server` (the kill switch works here too: no server, no covering).
2. Open Netflix in the TV Chrome (extension in **Cover** mode; reload the Netflix tab after installing or reloading the extension), open the popup and press **Start**.
3. Play. When a break starts the screen covers and mutes; the countdown (see [Overlay and trivia](#overlay-and-trivia)) runs down the time left in the whole break (Netflix's own timer), the curtain starts opening 5 s before the end, and the sound returns when Netflix removes the label.

The first few seconds of each break show through the closing curtain (muted), and the last few through the opening one. Pausing during a break holds the countdown. **Uncover now** keeps the screen open until that break ends. If Netflix renames its label, nothing covers (ads show); check with `research/netflix/netflix-ad-recorder.js` (instructions at its top).

## Logo templates

Learned logos are saved per program in the data folder's **`templates/`** (prod: `~/.local/share/kid-ad-shield/data/templates/`, one `.json` file each), so next week's game doesn't relearn. A new data folder starts with the logos shipped in `apps/server/templates/`; to ship a newly learned one with future releases, copy it there and commit it. Same channel, different show (e.g. NBC's SNF logo vs the regular peacock) = pick a different program name. Delete a file there, or press **Relearn** on the debug page, to start that program over.

## Reviewing breaks (the review page)

Open **http://127.0.0.1:8787/review** while the prod server is running (dev: port 8797).

- Pick the **program** (the names from the detector's Program dropdown) and the **airing** (one showing on one date).
- **Program started at:** set this once to the real start of the program (broadcast clock). Every time on the page is then counted from it (`1:05:03` = 1 h 5 min 3 s into the program), so it lines up with a recording that starts when the program starts. Until you set it, it's a guess: the first moment the detector saw (or `--program-start`).
- For each break, mark the **start** and the **end** separately as *OK*, *Too early* or *Too late*, plus how many seconds. Click **What the marks mean** on the page for which way is which.
- **Merge with next** joins two breaks that were really one (the detector split it and the ad showed for a moment). **Unmerge** undoes it; the original breaks and their marks are kept.
- Marks and merges are notes for judging detection; they don't change what the TV covers.
- **Trivia asked during this airing** lists every question shown, with its answer and when it came up (in program time).

Everything is stored in **`kid-ad-shield.db`** (SQLite, in the data folder: prod `~/.local/share/kid-ad-shield/data/`). An old `breaks.json` is imported once, as per-channel programs. A new airing starts when a program has been quiet on that channel for 3+ hours.

## Reviewing detection (log-only)

To check how good detection is before turning on covering, run:
```
just prod-server --log-only
```
(optionally `--program-start 19:30` if you want times counted from when the program began; otherwise 0:00:00 is the first moment the detector reported on the channel.)

- **`~/.local/share/kid-ad-shield/data/logs/breaks-<time>.log`**: one line when a break opens and one when it closes, e.g. `started -> 1:05:03, ended -> 1:07:23`, plus the broadcast clock time so you can line it up with a recording.
- **`~/.local/share/kid-ad-shield/data/logs/trace-<time>.csv`**: the logo score for every second. A real break shows scores near 0; use it to see why a break was missed or invented.
- **Detector debug page** (popup in the detector Chrome → *Detector debug*): shows the video, the corner the detector decided holds the logo, the learned logo pixels (red) and the current edges (cyan). If red isn't sitting on the logo, press **Relearn** during normal play.
- Start the detector during normal play, not a commercial: it spends the first ~90 s learning the logo.

## Behavior notes

- Covers from break start until 1.5 s before it ends; max 3 min per break (longer breaks leak their tail).
- On a break cover the countdown (moon, ring or scene) runs from the start of the cover to its end once the break's end is known (the usual case with a few minutes of lead). While the end is still being detected it waits and says **Back soon**. If the end is found late, it starts partly used up. It never counts past the 3-minute cap. Manual covers wait with no time.
- Breaks under ~15 s aren't covered (to avoid hiding replays).
- First ~90 s on a new channel: learning the logo, no covering. If a commercial was playing during that minute, use Relearn.
- Lead under ~20 s: covering gets less reliable. Pause the TV to rebuild it.
- `just prod-server --log-only` detects and prints breaks without covering. Use it for tuning.

## Troubleshooting

The dashboard's cards say the same as the server's status line (`detector ✓  tv ✓`): **Lost** or **Not connected** there is `✗` here.

| Symptom | Check |
|---|---|
| Netflix never covers | Popup on the Netflix tab says "Screen is not covered" during an ad? Pressed **Start**? Server running? Reloaded the tab after loading the extension? If all yes, Netflix may have renamed its label: run `research/netflix/netflix-ad-recorder.js` during a break. |
| `tv ✗` | TV tab open on tv.youtube.com? Mode = Cover? Reload tab after extension reloads. Popup title says **(DEV)**? Then that Chrome has the dev extension, which talks to the dev server: load the one in `~/.local/share/kid-ad-shield/extension/` instead. |
| Dashboard says "Detector Chrome: Open WITHOUT GPU off" | Close every detector Chrome window, then **Open the Chromes** again. |
| Dashboard won't open | Run `just prod-control` in a terminal and read what it prints. |
| `detector ✗` | Detector Chrome open and playing? Mode = Reporter? Badge says OK? If not, click the icon to restart capture. |
| `logo none` / `logo learning` | Wait ~90 s. If it stays `none`, open the debug page and check the mask; try Relearn during normal play. |
| Never covers | Run `just prod-server --log-only` first and check that breaks are logged; check the debug page shows the video crop. |
| Detector audio on TV | Detector video should auto-mute; mute the tab manually if not. |
| Detector shows on TV | Lid was closed. Open it, move the window back. |
