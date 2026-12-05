#!/bin/bash
# PTOS Launcher for Linux
# Handles both first-time setup and daily launch.
# Usage:  ./run_ptos_linux.sh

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
# This runs before the clone: on a minimal box git is absent, so cloning first
# failed, then `cd` failed, and the script carried on pointing PTOS_DIR at a
# directory with no ptos.py. Install it first, and stop clearly if we can't.
if ! command -v git >/dev/null 2>&1; then
    echo "Git not found. Installing..."
    if command -v apt &>/dev/null; then
        sudo apt update -qq && sudo apt install -y git 2>/dev/null
    elif command -v dnf &>/dev/null; then
        sudo dnf install -y git 2>/dev/null
    elif command -v pacman &>/dev/null; then
        sudo pacman -Sy --noconfirm git 2>/dev/null
    elif command -v zypper &>/dev/null; then
        sudo zypper install -y git 2>/dev/null
    fi
fi

if ! command -v git >/dev/null 2>&1; then
    echo ""
    echo "ERROR: Git is required to install and update PTOS."
    echo "Install it manually, e.g.:  sudo apt install git"
    exit 1
fi

# ── Locate PTOS directory ─────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

if [ ! -f "$SCRIPT_DIR/ptos.py" ]; then
    echo "ptos.py not found here — cloning from GitHub..."
    if ! git clone https://github.com/godwinburby/ptos.git "$SCRIPT_DIR/ptos"; then
        echo ""
        echo "ERROR: Could not clone PTOS from GitHub. Check your internet connection."
        exit 1
    fi
    cd "$SCRIPT_DIR/ptos" || { echo "ERROR: Could not enter $SCRIPT_DIR/ptos"; exit 1; }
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

# ── Find Python 3.11+ ─────────────────────────────────────────────────────────
PYTHON=""
for cmd in python3.13 python3.12 python3.11 python3 python; do
    if command -v "$cmd" &>/dev/null; then
        if "$cmd" -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" 2>/dev/null; then
            PYTHON="$cmd"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    echo "Python 3.11+ not found. Installing..."
    if command -v apt &>/dev/null; then
        sudo apt update -qq && sudo apt install -y python3.11 2>/dev/null || sudo apt install -y python3 2>/dev/null
    elif command -v dnf &>/dev/null; then
        sudo dnf install -y python3.11 2>/dev/null || sudo dnf install -y python3 2>/dev/null
    elif command -v pacman &>/dev/null; then
        sudo pacman -Sy --noconfirm python 2>/dev/null
    elif command -v zypper &>/dev/null; then
        sudo zypper install -y python311 2>/dev/null || sudo zypper install -y python3 2>/dev/null
    fi

    for cmd in python3.13 python3.12 python3.11 python3 python; do
        if command -v "$cmd" &>/dev/null; then
            if "$cmd" -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" 2>/dev/null; then
                PYTHON="$cmd"
                break
            fi
        fi
    done
fi

if [ -z "$PYTHON" ]; then
    echo ""
    echo "ERROR: Python 3.11 or higher is required but could not be installed."
    echo "Install it manually, e.g.:  sudo apt install python3.11"
    exit 1
fi
echo "Using $PYTHON ($($PYTHON --version))"

# ── Resolve data directory ────────────────────────────────────────────────────
PARENT_DIR="$(dirname "$PTOS_DIR")"
if [ -f "$PTOS_DIR/.ptos_home" ]; then
    DATA_DIR="$(cat "$PTOS_DIR/.ptos_home" | tr -d '[:space:]')"
    echo "Data directory: $DATA_DIR (from .ptos_home)"
else
    DATA_DIR="$PARENT_DIR/ptos-data"
    if [ ! -d "$DATA_DIR" ]; then
        echo ""
        echo "--- Creating data directory ---"
        mkdir -p "$DATA_DIR"
        echo "Data directory created at: $DATA_DIR"
    else
        echo "Data directory: $DATA_DIR"
    fi
    echo "$DATA_DIR" > "$PTOS_DIR/.ptos_home"
    echo "Configured .ptos_home -> $DATA_DIR"
fi

# ── Set PTOS_HOME for this session ──────────────────────────────────────────
export PTOS_HOME="$DATA_DIR"

# ── Install pip if missing (first-time only) ─────────────────────────────────
if [ ! -d "$DATA_DIR/config" ]; then
    if command -v apt &>/dev/null; then
        sudo apt update -qq && sudo apt install -y python3-pip 2>/dev/null || true
    elif command -v dnf &>/dev/null; then
        sudo dnf install -y python3-pip 2>/dev/null || true
    elif command -v pacman &>/dev/null; then
        sudo pacman -Sy --noconfirm python-pip 2>/dev/null || true
    elif command -v zypper &>/dev/null; then
        sudo zypper install -y python3-pip 2>/dev/null || true
    fi
fi

# ── Ensure pip works for THIS interpreter ───────────────────────────────────
# The distro packages above usually install pip for the system python, but the
# interpreter we picked (python3.11, pyenv, ...) may not have it. ensurepip
# ships with CPython, so it needs no network and no package manager.
if ! $PYTHON -m pip --version >/dev/null 2>&1; then
    echo "pip not found for $PYTHON — bootstrapping with ensurepip..."
    $PYTHON -m ensurepip --upgrade >/dev/null 2>&1 || true
fi

# Old pip (< 23.0.1, e.g. Ubuntu 22.04) rejects --break-system-packages as an
# unknown option, so pass it only when this pip actually understands it.
PIP_EXTRA=""
if $PYTHON -m pip install --help 2>/dev/null | grep -q -- '--break-system-packages'; then
    PIP_EXTRA=" --break-system-packages"
fi

# On a fresh install (no config/ yet) install requirements unconditionally, so a
# first run never depends on interpreting a failed probe. Daily launches keep
# the fast probe.
FRESH_INSTALL=0
if [ ! -d "$DATA_DIR/config" ]; then
    FRESH_INSTALL=1
fi

# ── Install runtime dependencies if missing ──────────────────────────────────
if [ "${PTOS_FORCE_PIP:-0}" = "1" ] || [ "$FRESH_INSTALL" = "1" ] || ! $PYTHON -c "import flask, tomli_w" 2>/dev/null; then
    echo ""
    echo "--- Installing runtime dependencies (flask, tomli-w) ---"
    if ! $PYTHON -m pip install -r "$PTOS_DIR/requirements.txt"$PIP_EXTRA --quiet; then
        echo "Retrying with full pip output..."
        if ! $PYTHON -m pip install -r "$PTOS_DIR/requirements.txt"$PIP_EXTRA; then
            echo ""
            echo "ERROR: Could not install Python packages required by PTOS."
            echo "Run this exact command, then re-run the launcher:"
            echo ""
            echo "  \"$PYTHON\" -m pip install -r \"$PTOS_DIR/requirements.txt\"$PIP_EXTRA"
            exit 1
        fi
    fi
    if ! $PYTHON -c "import flask, tomli_w" 2>/dev/null; then
        echo ""
        echo "ERROR: PTOS dependencies are missing (flask / tomli-w)."
        echo "Run this exact command, then re-run the launcher:"
        echo ""
        echo "  \"$PYTHON\" -m pip install -r \"$PTOS_DIR/requirements.txt\"$PIP_EXTRA"
        exit 1
    fi
    echo "Dependencies ready."
fi

# ── First-time init (only if config/ doesn't exist) ─────────────────────────
if [ ! -d "$DATA_DIR/config" ]; then
    echo ""
    echo "--- Initialising PTOS ---"
    if ! $PYTHON ptos.py --init; then
        echo ""
        echo "ERROR: ptos --init failed. See the messages above."
        exit 1
    fi

    echo ""
    echo "--- Your Name ---"
    echo "Enter your name (leave blank for 'User'):"
    read -r USER_NAME
    if [ -n "$USER_NAME" ]; then
        $PYTHON ptos.py --set-name "$USER_NAME" || echo "Warning: could not set name."
    fi

    echo ""
    echo "PTOS initialised."
fi

# ── Port (ask ptos.py, which reads [server] port the same way) ──────────────
PTOS_PORT=$("$PYTHON" -c "import ptos; print(ptos.get_config().get('server', {}).get('port', 5000))" 2>/dev/null)
case "$PTOS_PORT" in
    ''|*[!0-9]*) PTOS_PORT=5000 ;;
esac
PTOS_URL="http://localhost:$PTOS_PORT"

# ── Kill anything already on the port ───────────────────────────────────────
echo ""
echo "Checking port $PTOS_PORT..."
if command -v lsof &>/dev/null; then
    PID=$(lsof -ti:"$PTOS_PORT" 2>/dev/null || true)
    if [ -n "$PID" ]; then
        echo "Stopping process on port $PTOS_PORT (PID $PID)..."
        kill "$PID" 2>/dev/null || kill -9 "$PID" 2>/dev/null || true
    fi
elif command -v fuser &>/dev/null; then
    fuser -k "$PTOS_PORT"/tcp 2>/dev/null || true
fi
echo "Port $PTOS_PORT ready."

# ── Never start the server with missing runtime deps ────────────────────────
if ! $PYTHON -c "import flask, tomli_w" 2>/dev/null; then
    echo ""
    echo "ERROR: PTOS dependencies are missing (flask / tomli-w)."
    echo "Run this exact command, then re-run the launcher:"
    echo ""
    echo "  \"$PYTHON\" -m pip install -r \"$PTOS_DIR/requirements.txt\"$PIP_EXTRA"
    exit 1
fi

# ── Start Flask, then open browser ──────────────────────────────────────────
echo ""
echo "=========================================="
echo "  Starting PTOS Web Server"
echo "=========================================="
echo ""
echo "Open in browser: $PTOS_URL"
echo "Press Ctrl+C to stop."
echo ""

$PYTHON ptos_web.py &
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
    xdg-open "$PTOS_URL" 2>/dev/null || true
elif [ "$SERVER_READY" = "0" ]; then
    echo ""
    echo "Server is taking longer than usual to start"
    echo "Check the messages above for details."
    echo -n "Waiting "
    for i in $(seq 1 120); do
        if curl -s "$PTOS_URL" >/dev/null 2>&1; then
            echo ""
            echo "Server ready!"
            xdg-open "$PTOS_URL" 2>/dev/null || true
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
