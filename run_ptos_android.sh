#!/bin/bash
# PTOS Launcher for Android (Termux)
# Handles both first-time setup and daily launch.
# Usage:  bash run_ptos_android.sh

# Strip CRLF if present (curl / git may deliver Windows line endings)
if grep -q $'\r' "$0" 2>/dev/null; then
    sed 's/\r$//' "$0" > "$0.tmp" && mv "$0.tmp" "$0"
    exec bash "$0" "$@"
fi

echo "=========================================="
echo "  PTOS"
echo "=========================================="
echo ""

# ── Git (needed to clone, and for the update check below) ────────────────────
# This runs before the clone: on a fresh Termux git is absent, so cloning first
# failed, then `pkg install git` ran too late and the next launch worked. One
# launch should be enough.
if ! command -v git &>/dev/null; then
    echo "Installing git..."
    pkg update -y
    pkg install -y git
fi

if ! command -v git &>/dev/null; then
    echo ""
    echo "ERROR: Git is required to install and update PTOS."
    echo "Install it manually:  pkg install git"
    exit 1
fi

# ── Locate PTOS directory ─────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ ! -f "$SCRIPT_DIR/ptos.py" ] && [ -f "$HOME/ptos/ptos.py" ]; then
    SCRIPT_DIR="$HOME/ptos"
fi

if [ ! -f "$SCRIPT_DIR/ptos.py" ]; then
    echo "ptos.py not found — cloning from GitHub..."
    if ! git clone https://github.com/godwinburby/ptos.git "$HOME/ptos"; then
        echo ""
        echo "ERROR: Could not clone PTOS from GitHub. Check your internet connection."
        exit 1
    fi
    cd "$HOME/ptos" || { echo "ERROR: Could not enter $HOME/ptos"; exit 1; }
else
    cd "$SCRIPT_DIR" || { echo "ERROR: Could not enter $SCRIPT_DIR"; exit 1; }
fi
PTOS_DIR="$(pwd)"

# ── Git pull (if repo) — checked on every launch, BEFORE dependencies and
# first-time init, so a launcher fix can reach an install whose launcher would
# otherwise fail before it ever got here ─────────────────────────────────────
if [ -d ".git" ]; then
    echo "Checking for updates..."
    # Bound the check so a dead network can't stall the launcher. Without
    # timeout we skip the check entirely rather than fetch unbounded.
    if command -v timeout >/dev/null 2>&1; then
        # Distinguish a failed fetch from a genuine "up to date": comparing
        # HEAD against a stale origin/main after a silent fetch failure used
        # to print "Already on latest version." while the remote had moved.
        if GIT_TERMINAL_PROMPT=0 timeout 8 git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=5 fetch --quiet origin main 2>/dev/null; then
            LOCAL=$(git rev-parse HEAD 2>/dev/null)
            REMOTE=$(git rev-parse origin/main 2>/dev/null)
            if [ "$LOCAL" = "$REMOTE" ]; then
                echo "Already on latest version."
            else
                echo "Updating..."
                if timeout 30 git pull --ff-only origin main; then
                    echo "Updated to latest version."
                else
                    echo "Could not reach GitHub — continuing with local version."
                fi
            fi
        else
            echo "Update check failed (offline?) — continuing with local version."
        fi
    else
        echo "Skipping update check ('timeout' not available)."
    fi
else
    echo "Not a git repo — skipping update check."
fi

# ── Storage permission (optional) ──────────────────────────────────────────
if [ ! -d "$HOME/storage/shared" ]; then
    echo "Requesting storage permission (optional — needed for data folder)..."
    termux-setup-storage
    sleep 3
    if [ -d "$HOME/storage/shared" ]; then
        echo "Storage permission granted."
    else
        echo "Storage permission not granted (you can grant it later if needed)."
    fi
fi

# ── Create data folder in shared storage ────────────────────────────────────
# Android separates code ($HOME/ptos) from data (~/storage/shared/ptos-data)
# so file managers and folder-sync tools can access the data folder directly.
DATA_DIR="$HOME/storage/shared/ptos-data"
if [ -d "$HOME/storage/shared" ]; then
    if [ ! -d "$DATA_DIR" ]; then
        echo "Creating data folder: $DATA_DIR"
        mkdir -p "$DATA_DIR"
    else
        echo "Data folder: $DATA_DIR"
    fi
    # Write .ptos_home if missing or different
    BOOTSTRAP="$PTOS_DIR/.ptos_home"
    CURRENT_HOME=""
    if [ -f "$BOOTSTRAP" ]; then
        CURRENT_HOME="$(cat "$BOOTSTRAP")"
    fi
    if [ "$CURRENT_HOME" != "$DATA_DIR" ]; then
        echo "$DATA_DIR" > "$BOOTSTRAP"
        echo "Configured .ptos_home -> $DATA_DIR"
    fi
else
    echo "Shared storage not available — data will stay in code folder."
    echo "Run 'termux-setup-storage' and re-run to separate data from code."
    DATA_DIR="$PTOS_DIR"
fi

# ── Set PTOS_HOME for this session ─────────────────────────────────────────
export PTOS_HOME="$DATA_DIR"

# ── Install Python if missing ────────────────────────────────────────────────
if ! command -v python &>/dev/null || ! python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" 2>/dev/null; then
    echo "Python 3.11+ not found. Installing..."
    pkg update -y
    pkg install -y python
fi

if ! python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" 2>/dev/null; then
    echo "ERROR: Python 3.11+ could not be installed."
    echo "Try manually:  pkg install python"
    exit 1
fi

# ── Install git first-time extras ───────────────────────────────────────────
# git itself is ensured above, before the clone. termux-api drives the
# notifications, so it is only needed once PTOS exists.
if [ ! -d "$DATA_DIR/config" ]; then
    # Install termux-api for notifications
    if ! command -v termux-notification &>/dev/null; then
        echo "Installing termux-api for notifications..."
        pkg install -y termux-api
    fi
fi

# ── Ensure pip works for THIS interpreter (Termux python ships without it on
# some builds) ──────────────────────────────────────────────────────────────
if ! python -m pip --version >/dev/null 2>&1; then
    echo "pip not found — bootstrapping with ensurepip..."
    python -m ensurepip --upgrade >/dev/null 2>&1 || true
fi

# On a fresh install (no config/ yet) install requirements unconditionally, so a
# first run never depends on interpreting a failed probe. Daily launches keep
# the fast probe.
FRESH_INSTALL=0
if [ ! -d "$DATA_DIR/config" ]; then
    FRESH_INSTALL=1
fi

# ── Install runtime dependencies if missing ──────────────────────────────────
if [ "${PTOS_FORCE_PIP:-0}" = "1" ] || [ "$FRESH_INSTALL" = "1" ] || ! python -c "import flask, tomli_w" 2>/dev/null; then
    echo "Installing runtime dependencies (flask, tomli-w)..."
    if ! python -m pip install -r "$PTOS_DIR/requirements.txt" --quiet; then
        echo "Retrying with full pip output..."
        if ! python -m pip install -r "$PTOS_DIR/requirements.txt"; then
            echo ""
            echo "ERROR: Could not install Python packages required by PTOS."
            echo "Run this exact command, then re-run the launcher:"
            echo ""
            echo "  python -m pip install -r \"$PTOS_DIR/requirements.txt\""
            exit 1
        fi
    fi
    if ! python -c "import flask, tomli_w" 2>/dev/null; then
        echo ""
        echo "ERROR: PTOS dependencies are missing (flask / tomli-w)."
        echo "Run this exact command, then re-run the launcher:"
        echo ""
        echo "  python -m pip install -r \"$PTOS_DIR/requirements.txt\""
        exit 1
    fi
    echo "Dependencies ready."
fi

# ── Warn if termux-api missing ─────────────────────────────────────────────
if ! command -v termux-notification &>/dev/null; then
    echo "WARNING: termux-api not installed — notifications won't work."
    echo "Install with: pkg install termux-api"
    echo "Also install Termux:API app from F-Droid or Play Store."
fi

# ── First-time init (only if config/ doesn't exist) ────────────────────────
if [ ! -d "$DATA_DIR/config" ]; then
    echo ""
    echo "--- Initialising PTOS ---"
    if ! python ptos.py --init; then
        echo ""
        echo "ERROR: ptos --init failed. See the messages above."
        exit 1
    fi

    echo ""
    echo "--- Your Name ---"
    echo "Enter your name (leave blank for 'User'):"
    read -r USER_NAME
    if [ -n "$USER_NAME" ]; then
        python ptos.py --set-name "$USER_NAME" || echo "Warning: could not set name."
    fi

    echo ""
    echo "PTOS initialised."
fi

# ── Refresh run copies (after the pull so they track the latest launcher) ──
cp "$PTOS_DIR/run_ptos_android.sh" "$HOME/run_ptos_android.sh" 2>/dev/null || true
chmod +x "$HOME/run_ptos_android.sh" 2>/dev/null || true

# Termux:Widget blocks symlinks outside ~/.shortcuts/, so the widget runs a
# tiny wrapper copy, not a link. It re-execs the launcher, which checks for
# updates on every launch.
mkdir -p "$HOME/.shortcuts"
{
    echo '#!/bin/bash'
    echo "exec bash \"$PTOS_DIR/run_ptos_android.sh\""
} > "$HOME/.shortcuts/run_ptos.sh"
chmod +x "$HOME/.shortcuts/run_ptos.sh" 2>/dev/null || true
echo "Widget shortcut: ~/.shortcuts/run_ptos.sh"

# ── Port (ask ptos.py, which reads [server] port the same way) ─────────────
PTOS_PORT=$(python -c "import ptos; print(ptos.get_config().get('server', {}).get('port', 5000))" 2>/dev/null)
case "$PTOS_PORT" in
    ''|*[!0-9]*) PTOS_PORT=5000 ;;
esac
PTOS_URL="http://localhost:$PTOS_PORT"

# ── Kill anything already on the port ──────────────────────────────────────
pkill -f "python.*ptos_web.py" 2>/dev/null || true

# ── Never start the server with missing runtime deps ────────────────────────
if ! python -c "import flask, tomli_w" 2>/dev/null; then
    echo ""
    echo "ERROR: PTOS dependencies are missing (flask / tomli-w)."
    echo "Run this exact command, then re-run the launcher:"
    echo ""
    echo "  python -m pip install -r \"$PTOS_DIR/requirements.txt\""
    exit 1
fi

# ── Start Flask, then open browser ──────────────────────────────────────────
echo ""
echo "Starting PTOS Web Server..."
echo "Open in browser: $PTOS_URL"
echo ""

python ptos_web.py &
FLASK_PID=$!

# Wait for Flask to be ready (up to 15s), polling 4x faster and giving up
# early if the server process died instead of waiting out the full timeout.
echo -n "Waiting for server "
SERVER_READY=0
for i in $(seq 1 60); do
    if curl -s "$PTOS_URL" >/dev/null 2>&1; then
        SERVER_READY=1
        echo ""
        break
    fi
    if ! kill -0 "$FLASK_PID" 2>/dev/null; then
        echo ""
        echo "Server process exited — see the errors above."
        SERVER_READY=-1
        break
    fi
    echo -n "."
    sleep 0.25
done

if [ "$SERVER_READY" = "1" ]; then
    echo "Server ready!"
    am start -a android.intent.action.VIEW -d "$PTOS_URL" >/dev/null 2>&1 || true
elif [ "$SERVER_READY" = "0" ]; then
    echo ""
    echo "Server is taking longer than usual to start"
    echo "Check the messages above for details."
    echo -n "Waiting "
    for i in $(seq 1 120); do
        if curl -s "$PTOS_URL" >/dev/null 2>&1; then
            echo ""
            echo "Server ready!"
            am start -a android.intent.action.VIEW -d "$PTOS_URL" >/dev/null 2>&1 || true
            break
        fi
        if ! kill -0 "$FLASK_PID" 2>/dev/null; then
            echo ""
            echo "Server process exited — see the errors above."
            break
        fi
        echo -n "."
        sleep 1
    done
    echo ""
fi
wait $FLASK_PID
