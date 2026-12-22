# Sourced by justfile recipes that need Node: if node isn't on PATH (nvm only
# sets it up in interactive shells), load nvm's default version.
if ! command -v node >/dev/null 2>&1; then
    export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
    # shellcheck disable=SC1091
    [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
fi
command -v node >/dev/null 2>&1 || { echo "Node isn't installed (see README: Tools)." >&2; return 1 2>/dev/null || exit 1; }
