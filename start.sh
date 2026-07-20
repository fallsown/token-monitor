#!/bin/bash
# Token Monitor launcher script
# Starts the macOS menu bar app for monitoring daily AI token usage

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Activate venv if it exists, otherwise use system python
if [ -f "$SCRIPT_DIR/.venv/bin/python" ]; then
    PYTHON="$SCRIPT_DIR/.venv/bin/python"
else
    PYTHON="python3"
fi

# Check if the app dependencies are installed
if ! $PYTHON -c "import rumps, WebKit" 2>/dev/null; then
    echo "Token Monitor dependencies not found. Setting up environment..."
    python3 -m venv "$SCRIPT_DIR/.venv"
    "$SCRIPT_DIR/.venv/bin/python" -m pip install -r "$SCRIPT_DIR/requirements.txt"
    PYTHON="$SCRIPT_DIR/.venv/bin/python"
fi

exec $PYTHON -m token_monitor "$@"
