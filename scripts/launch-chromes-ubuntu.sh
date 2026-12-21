#!/usr/bin/env bash
# Kid Ad Shield: starts both Chromes on Ubuntu, each on tv.youtube.com.
#   TV Chrome:       hardware acceleration on (goes on the TV).
#   Detector Chrome: its own profile, GPU off (stays on the laptop screen).
# Which Chrome profiles and server port come from settings.json at the root of
# this copy. Prod: the TV uses your normal profile and the detector
# ~/.chrome-detector. Dev (the repo): both use their own dev profiles, so dev
# never touches the prod Chromes.
# Both keep running after this script (and its terminal) exits. Start server.py separately.
# Run: bash scripts/launch-chromes-ubuntu.sh

URL='https://tv.youtube.com/'
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
setting() {   # setting KEY: prints the value from settings.json ("" for null), ~ expanded
  python3 -c 'import json, os, sys; v = json.load(open(sys.argv[1])).get(sys.argv[2])
print("" if v is None else os.path.expanduser(str(v)))' "$ROOT/settings.json" "$1"
}
ENV=$(setting env) || exit 1
PORT=$(setting server_port)
TV_PROFILE=$(setting chrome_tv_profile)          # empty = your normal profile
DETECTOR_PROFILE=$(setting chrome_detector_profile)

chrome=$(command -v google-chrome || command -v google-chrome-stable)
if [ -z "$chrome" ]; then
  echo "Google Chrome not found. Install it from https://www.google.com/chrome/ (needs 116 or newer)."
  exit 1
fi

# A second launch of an already-running profile only opens a new window in it,
# and the running Chrome keeps the flags it started with.
running=$(pgrep -af -- "--user-data-dir=$DETECTOR_PROFILE( |$)")
if [ -n "$running" ] && ! grep -q -- '--disable-gpu' <<<"$running"; then
  echo "WARNING: detector Chrome is already running WITHOUT --disable-gpu, so tab capture"
  echo "         will give black frames. Quit it (all its windows) and run this again."
fi

launch() { setsid "$chrome" "$@" >/dev/null 2>&1 </dev/null & }

if [ -n "$TV_PROFILE" ]; then
  launch --user-data-dir="$TV_PROFILE" --no-first-run --no-default-browser-check \
         --new-window "$URL"                                                  # TV, own profile
else
  launch --new-window "$URL"                                                  # TV, normal profile
fi
launch --user-data-dir="$DETECTOR_PROFILE" --disable-gpu \
       --no-first-run --no-default-browser-check --new-window "$URL"          # detector

echo "Started the $ENV TV Chrome and detector Chrome ($chrome)."
if ! (exec 3<>/dev/tcp/127.0.0.1/"$PORT") 2>/dev/null; then
  echo "The $ENV server.py is not running yet (port $PORT). Start it with:"
  echo "  gnome-session-inhibit --inhibit idle python3 $ROOT/apps/server/server.py"
fi
echo
echo "Next:"
echo "  Detector window (popup mode Reporter): keep it on the laptop screen, visible, quality lowest."
echo "    Popup: pick the Program, Start capture."
echo "  TV window (popup mode Cover): drag it to the TV, fullscreen. Popup: Start. Pause ~5 min, then play."
