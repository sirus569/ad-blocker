# Kid Ad Shield tasks. Run `just` to list them.
# Dev tasks run this repo (dev settings, settings.json). Prod tasks run the
# installed copy in ~/.local/share/kid-ad-shield (see scripts/install.py).

prod := env_var_or_default("KAS_PREFIX", env_var("HOME") / ".local/share/kid-ad-shield")

default:
    @just --list

# --- dev ---

# Dev server (port 8797, data in ./data); extra flags pass through, e.g. just server --log-only
server *FLAGS:
    python3 apps/server/server.py {{FLAGS}}

# Dev control app: backend on 8796 plus the dashboard with hot reload, open http://127.0.0.1:8795
control *FLAGS:
    #!/usr/bin/env bash
    set -euo pipefail
    . scripts/node-env.sh
    [ -d apps/control/web/node_modules ] || (cd apps/control/web && npm ci)
    uv run --project apps/control kas-control {{FLAGS}} &
    api=$!
    trap 'kill -INT $api 2>/dev/null; wait $api' EXIT
    cd apps/control/web && npm run dev

# Dev TV and detector Chromes, in their own dev profiles (Ubuntu)
chromes:
    bash scripts/launch-chromes-ubuntu.sh

# Syntax checks, a server smoke test and the control app's tests
check:
    python3 scripts/check.py

# --- release (from main, on either machine) ---

# Bump the version, tag vVERSION and push: just release 2.2.0
release VERSION *FLAGS:
    python3 scripts/release.py {{VERSION}} {{FLAGS}}

# --- prod (home theater ThinkPad) ---

# Install a release tag as prod: just install v2.2.0
install TAG *FLAGS:
    python3 scripts/install.py install {{TAG}} {{FLAGS}}

# Switch prod back to the previous release (or a given one)
rollback *VERSION:
    python3 scripts/install.py rollback {{VERSION}}

# Installed releases and recent installs
releases:
    python3 scripts/install.py list

# Prod server, keeping the screen awake on Ubuntu
prod-server *FLAGS:
    #!/usr/bin/env bash
    cmd=(python3 "{{prod}}/current/apps/server/server.py" {{FLAGS}})
    if command -v gnome-session-inhibit >/dev/null; then cmd=(gnome-session-inhibit --inhibit idle "${cmd[@]}"); fi
    exec "${cmd[@]}"

# Prod control app, opening its dashboard window (the same as the app-grid icon)
prod-control:
    "{{prod}}/current/apps/control/.venv/bin/kas-control" --open

# Prod TV and detector Chromes (Ubuntu)
prod-chromes:
    bash "{{prod}}/current/scripts/launch-chromes-ubuntu.sh"
