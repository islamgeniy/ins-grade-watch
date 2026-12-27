#!/bin/sh
# Launch from the extracted folder on macOS or Linux.
set -eu
cd "$(dirname "$0")"

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    echo "Install Python 3.10 or newer, then try again." >&2
    exit 1
fi

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
python=.venv/bin/python
if [ ! -f .venv/.ready ] || [ requirements.txt -nt .venv/.ready ]; then
    "$python" -m pip install -r requirements.txt
    if [ "${1-}" = env ]; then
        exec "$python" watch.py "$@"
    fi
    if ! command -v chromium >/dev/null 2>&1; then
        "$python" -m playwright install chromium
    fi
    touch .venv/.ready
fi

if [ "$#" -gt 0 ]; then
    exec "$python" watch.py "$@"
fi

if [ ! -f "$HOME/.ins-grade-watch/access.json" ] || [ ! -f "$HOME/.ins-grade-watch/state.json" ]; then
    "$python" watch.py setup
fi
exec "$python" watch.py run
